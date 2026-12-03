import base64
import hashlib
import hmac
import json
import os
import socket
import time
import secrets
from contextlib import asynccontextmanager
from datetime import date, datetime, timezone, timedelta

from fastapi import Body, Depends, FastAPI, Header, HTTPException, Query, Response
from sqlalchemy import case
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from .database import SessionLocal, init_db
from .models import CalendarConnection, CalendarEventCache, OAuthState, Label, Project, Task, task_labels
from . import google_calendar
from .schemas import (
    LabelCreate,
    LabelOut,
    LabelPatch,
    ProjectCreate,
    ProjectOut,
    ProjectPatch,
    TaskComplete,
    TaskCreate,
    TaskOut,
    TaskPatch,
)

SECRET_KEY = os.getenv("SECRET_KEY", "dev-secret-change-me")


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(title="TaskFlow tasks service", version="2.0.0", lifespan=lifespan)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def read_token(token: str):
    try:
        payload, signature = token.split(".")
        expected = hmac.new(SECRET_KEY.encode(), payload.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(signature, expected):
            return None
        data = json.loads(base64.urlsafe_b64decode(payload))
        return data if data["exp"] > time.time() else None
    except (ValueError, TypeError, KeyError, json.JSONDecodeError):
        return None


def current_user(authorization: str | None = Header(default=None)) -> int:
    token = authorization[7:] if authorization and authorization.startswith("Bearer ") else None
    data = read_token(token) if token else None
    if not data:
        raise HTTPException(status_code=401, detail="invalid token")
    try:
        return int(data["uid"])
    except (KeyError, TypeError, ValueError):
        raise HTTPException(status_code=401, detail="invalid token")


def own_project(db: Session, owner_id: int, project_id: int) -> Project:
    project = db.query(Project).filter_by(id=project_id, owner_id=owner_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="project not found")
    return project


def own_label(db: Session, owner_id: int, label_id: int) -> Label:
    label = db.query(Label).filter_by(id=label_id, owner_id=owner_id).first()
    if not label:
        raise HTTPException(status_code=404, detail="label not found")
    return label


def set_task_labels(db: Session, owner_id: int, ids: list[int]) -> list[Label]:
    unique_ids = list(dict.fromkeys(ids))
    if not unique_ids:
        return []
    labels = db.query(Label).filter(Label.owner_id == owner_id, Label.id.in_(unique_ids)).all()
    if len(labels) != len(unique_ids):
        raise HTTPException(status_code=404, detail="one or more labels not found")
    return labels


def task_out(task: Task) -> TaskOut:
    return TaskOut(
        id=task.id,
        title=task.title,
        description=task.description or "",
        done=bool(task.done),
        priority=task.priority or 4,
        project_id=task.project_id,
        labels=[LabelOut.model_validate(label) for label in task.labels],
        local_due_date=task.local_due_date,
        due_at_utc=task.due_at_utc,
        is_all_day=bool(task.is_all_day),
        duration_minutes=task.duration_minutes,
        updated_at_utc=task.updated_at_utc or datetime.now(timezone.utc),
        google_event_linked=bool(task.google_event_id),
        google_sync_suppressed=bool(task.google_sync_suppressed),
        schedule_updated_at_utc=task.schedule_updated_at_utc or task.updated_at_utc,
    )


def utc_datetime(value: datetime | None) -> datetime | None:
    return value.astimezone(timezone.utc) if value is not None else None


def apply_schedule(task: Task, values: dict) -> None:
    for key in ("local_due_date", "due_at_utc", "is_all_day", "duration_minutes"):
        if key in values:
            setattr(task, key, values[key])
    local_date = task.local_due_date or (task.due_at_utc.date() if task.due_at_utc is not None else None)
    task.due_at_utc = utc_datetime(task.due_at_utc)
    if task.due_at_utc is not None:
        task.local_due_date = local_date
        task.is_all_day = False
        task.duration_minutes = task.duration_minutes or 60
    if task.is_all_day:
        task.due_at_utc = None
        task.duration_minutes = None
    if task.local_due_date is None:
        task.due_at_utc = None
        task.is_all_day = False
        task.duration_minutes = None


@app.get("/healthz")
def healthz():
    return {"status": "ok"}


@app.get("/info")
def info():
    return {"served_by": socket.gethostname()}


@app.get("/projects", response_model=list[ProjectOut])
def list_projects(owner_id: int = Depends(current_user), db: Session = Depends(get_db)):
    return db.query(Project).filter_by(owner_id=owner_id).order_by(Project.name.asc()).all()


@app.post("/projects", response_model=ProjectOut, status_code=201)
def create_project(payload: ProjectCreate, owner_id: int = Depends(current_user), db: Session = Depends(get_db)):
    project = Project(owner_id=owner_id, name=payload.name, color=payload.color)
    db.add(project)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="project name already exists")
    db.refresh(project)
    return project


@app.patch("/projects/{project_id}", response_model=ProjectOut)
def update_project(
    project_id: int,
    payload: ProjectPatch,
    owner_id: int = Depends(current_user),
    db: Session = Depends(get_db),
):
    project = own_project(db, owner_id, project_id)
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(project, key, value)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="project name already exists")
    db.refresh(project)
    return project


@app.delete("/projects/{project_id}", status_code=204)
def delete_project(project_id: int, owner_id: int = Depends(current_user), db: Session = Depends(get_db)):
    project = own_project(db, owner_id, project_id)
    db.query(Task).filter_by(owner_id=owner_id, project_id=project_id).update({Task.project_id: None})
    db.delete(project)
    db.commit()
    return Response(status_code=204)


@app.get("/labels", response_model=list[LabelOut])
def list_labels(owner_id: int = Depends(current_user), db: Session = Depends(get_db)):
    return db.query(Label).filter_by(owner_id=owner_id).order_by(Label.name.asc()).all()


@app.post("/labels", response_model=LabelOut, status_code=201)
def create_label(payload: LabelCreate, owner_id: int = Depends(current_user), db: Session = Depends(get_db)):
    label = Label(owner_id=owner_id, name=payload.name, color=payload.color)
    db.add(label)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="label name already exists")
    db.refresh(label)
    return label


@app.patch("/labels/{label_id}", response_model=LabelOut)
def update_label(
    label_id: int,
    payload: LabelPatch,
    owner_id: int = Depends(current_user),
    db: Session = Depends(get_db),
):
    label = own_label(db, owner_id, label_id)
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(label, key, value)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="label name already exists")
    db.refresh(label)
    return label


@app.delete("/labels/{label_id}", status_code=204)
def delete_label(label_id: int, owner_id: int = Depends(current_user), db: Session = Depends(get_db)):
    label = own_label(db, owner_id, label_id)
    for task in list(label.tasks):
        task.labels.remove(label)
    db.delete(label)
    db.commit()
    return Response(status_code=204)


@app.get("/tasks")
def list_tasks(
    view: str | None = None,
    project_id: int | None = None,
    label_id: int | None = None,
    priority: int | None = Query(default=None, ge=1, le=4),
    completed: bool | None = None,
    q: str | None = Query(default=None, max_length=200),
    from_date: date | None = Query(default=None, alias="from"),
    to_date: date | None = Query(default=None, alias="to"),
    owner_id: int = Depends(current_user),
    db: Session = Depends(get_db),
):
    query = db.query(Task).options(selectinload(Task.labels)).filter(Task.owner_id == owner_id)
    if view == "inbox":
        query = query.filter(Task.local_due_date.is_(None))
    elif view == "today" and from_date:
        query = query.filter(Task.local_due_date == from_date)
    elif view == "upcoming":
        if from_date:
            query = query.filter(Task.local_due_date >= from_date)
        if to_date:
            query = query.filter(Task.local_due_date <= to_date)
    if project_id is not None:
        query = query.filter(Task.project_id == project_id)
    if label_id is not None:
        own_label(db, owner_id, label_id)
        query = query.filter(Task.labels.any(Label.id == label_id))
    if priority is not None:
        query = query.filter(Task.priority == priority)
    if completed is not None:
        query = query.filter(Task.done.is_(completed))
    if q:
        search = f"%{q.strip()}%"
        query = query.filter((Task.title.ilike(search)) | (Task.description.ilike(search)))
    tasks = query.order_by(
        case((Task.local_due_date.is_(None), 1), else_=0),
        Task.local_due_date.asc(),
        Task.priority.asc(),
        Task.id.asc(),
    ).all()
    return {"served_by": socket.gethostname(), "tasks": [task_out(task) for task in tasks]}


@app.post("/tasks", response_model=TaskOut, status_code=201)
def create_task(payload: TaskCreate, owner_id: int = Depends(current_user), db: Session = Depends(get_db)):
    if payload.project_id is not None:
        own_project(db, owner_id, payload.project_id)
    task = Task(
        owner_id=owner_id,
        title=payload.title,
        description=payload.description.strip(),
        priority=payload.priority,
        project_id=payload.project_id,
        labels=set_task_labels(db, owner_id, payload.label_ids),
        local_due_date=payload.local_due_date,
        due_at_utc=payload.due_at_utc,
        is_all_day=payload.is_all_day,
        duration_minutes=payload.duration_minutes,
    )
    apply_schedule(task, payload.model_dump())
    db.add(task)
    task.schedule_updated_at_utc = datetime.now(timezone.utc)
    db.commit()
    db.refresh(task)
    return task_out(task)


def own_task(db: Session, owner_id: int, task_id: int) -> Task:
    task = (
        db.query(Task)
        .options(selectinload(Task.labels))
        .filter_by(id=task_id, owner_id=owner_id)
        .first()
    )
    if not task:
        raise HTTPException(status_code=404, detail="task not found")
    return task


@app.patch("/tasks/{task_id}", response_model=TaskOut)
def update_task(
    task_id: int,
    payload: TaskPatch | None = Body(default=None),
    owner_id: int = Depends(current_user),
    db: Session = Depends(get_db),
):
    task = own_task(db, owner_id, task_id)
    if payload is None:
        # Keep the original CRUD demo's empty-body toggle behavior.
        task.done = not task.done
        db.commit()
        db.refresh(task)
        return task_out(task)

    values = payload.model_dump(exclude_unset=True)
    schedule_changed = any(key in values for key in ("title", "description", "local_due_date", "due_at_utc", "is_all_day", "duration_minutes"))
    if "project_id" in values and values["project_id"] is not None:
        own_project(db, owner_id, values["project_id"])
    if "label_ids" in values:
        task.labels = set_task_labels(db, owner_id, values.pop("label_ids") or [])
    for key in ("title", "description", "done", "priority", "project_id"):
        if key in values:
            setattr(task, key, values[key].strip() if key == "description" else values[key])
    apply_schedule(task, values)
    task.updated_at_utc = datetime.now(timezone.utc)
    if schedule_changed:
        task.schedule_updated_at_utc = task.updated_at_utc
    db.commit()
    db.refresh(task)
    return task_out(task)


@app.post("/tasks/{task_id}/complete", response_model=TaskOut)
def complete_task(
    task_id: int,
    payload: TaskComplete,
    owner_id: int = Depends(current_user),
    db: Session = Depends(get_db),
):
    task = own_task(db, owner_id, task_id)
    task.done = payload.done
    task.updated_at_utc = datetime.now(timezone.utc)
    db.commit()
    db.refresh(task)
    return task_out(task)


@app.delete("/tasks/{task_id}", status_code=204)
def delete_task(task_id: int, owner_id: int = Depends(current_user), db: Session = Depends(get_db)):
    task = own_task(db, owner_id, task_id)
    db.delete(task)
    db.commit()
    return Response(status_code=204)


def oauth_owner(db: Session, state: str) -> OAuthState:
    digest = hashlib.sha256(state.encode()).hexdigest()
    record = db.query(OAuthState).filter_by(state_hash=digest).first()
    if not record or record.expires_at_utc.replace(tzinfo=timezone.utc) < datetime.now(timezone.utc):
        raise HTTPException(status_code=400, detail="Google connection expired; please connect again")
    db.delete(record)
    db.commit()
    return record


@app.get("/calendar/google/status")
def calendar_status(owner_id: int = Depends(current_user), db: Session = Depends(get_db)):
    connection = db.query(CalendarConnection).filter_by(owner_id=owner_id).first()
    return {"configured": google_calendar.configured(), "connected": bool(connection),
            "email": connection.email if connection else None,
            "sync_enabled": bool(connection and connection.sync_enabled)}


@app.get("/calendar/google/connect")
def calendar_connect(owner_id: int = Depends(current_user), db: Session = Depends(get_db)):
    if not google_calendar.configured():
        raise HTTPException(status_code=503, detail="Add Google OAuth credentials to the local .env file first")
    state = secrets.token_urlsafe(32)
    db.add(OAuthState(state_hash=hashlib.sha256(state.encode()).hexdigest(), owner_id=owner_id,
                      expires_at_utc=datetime.now(timezone.utc) + timedelta(minutes=10)))
    db.commit()
    return {"authorization_url": google_calendar.authorization_url(state)}


@app.get("/calendar/google/callback")
def calendar_callback(code: str | None = None, state: str | None = None, error: str | None = None,
                      db: Session = Depends(get_db)):
    if error:
        return Response(status_code=303, headers={"Location": "/?calendar=denied"})
    if not code or not state:
        raise HTTPException(status_code=400, detail="Google did not return an authorization code")
    record = oauth_owner(db, state)
    try:
        token = google_calendar.exchange(code)
        if not token.get("refresh_token"):
            raise HTTPException(status_code=400, detail="Google did not return a refresh token; disconnect and reconnect")
        from .google_calendar import cipher
        encrypted = cipher().encrypt(token["refresh_token"].encode()).decode()
        connection = db.query(CalendarConnection).filter_by(owner_id=record.owner_id).first()
        if not connection:
            connection = CalendarConnection(owner_id=record.owner_id, calendar_id="primary", sync_enabled=False)
            db.add(connection)
        connection.encrypted_refresh_token = encrypted
        connection.email = token.get("email")
        db.commit()
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Google connection failed: {str(exc)[:180]}")
    return Response(status_code=303, headers={"Location": "/?calendar=connected"})


@app.patch("/calendar/google/settings")
def calendar_settings(payload: dict, owner_id: int = Depends(current_user), db: Session = Depends(get_db)):
    connection = db.query(CalendarConnection).filter_by(owner_id=owner_id).first()
    if not connection:
        raise HTTPException(status_code=409, detail="Connect Google Calendar first")
    connection.sync_enabled = bool(payload.get("sync_enabled"))
    db.commit()
    return {"sync_enabled": connection.sync_enabled}


@app.post("/calendar/google/disconnect")
def calendar_disconnect(owner_id: int = Depends(current_user), db: Session = Depends(get_db)):
    connection = db.query(CalendarConnection).filter_by(owner_id=owner_id).first()
    if connection:
        db.delete(connection)
        db.query(CalendarEventCache).filter_by(owner_id=owner_id).delete()
        for task in db.query(Task).filter_by(owner_id=owner_id).all():
            task.google_event_id = None
            task.google_sync_suppressed = False
        db.commit()
    return {"connected": False}


@app.get("/calendar/events")
def calendar_events(from_date: date = Query(alias="from"), to_date: date = Query(alias="to"),
                    owner_id: int = Depends(current_user), db: Session = Depends(get_db)):
    return {"events": [{"id": item.google_event_id, "title": item.title,
                        "start": item.starts_at_utc.isoformat() if item.starts_at_utc else None,
                        "end": item.ends_at_utc.isoformat() if item.ends_at_utc else None,
                        "date": item.local_start_date.isoformat() if item.local_start_date else None,
                        "all_day": item.is_all_day}
                       for item in db.query(CalendarEventCache).filter(
                           CalendarEventCache.owner_id == owner_id,
                           CalendarEventCache.local_start_date >= from_date,
                           CalendarEventCache.local_start_date <= to_date).all()]}


@app.post("/calendar/google/sync")
def calendar_sync(payload: dict, owner_id: int = Depends(current_user), db: Session = Depends(get_db)):
    connection = db.query(CalendarConnection).filter_by(owner_id=owner_id).first()
    if not connection:
        raise HTTPException(status_code=409, detail="Connect Google Calendar first")
    start = date.fromisoformat(payload.get("from", date.today().isoformat()))
    end = date.fromisoformat(payload.get("to", (date.today() + timedelta(days=90)).isoformat()))
    try:
        items = google_calendar.list_events(connection, f"{start.isoformat()}T00:00:00Z",
                                            f"{(end + timedelta(days=1)).isoformat()}T00:00:00Z")
        for event in items:
            if event.get("status") == "cancelled":
                db.query(CalendarEventCache).filter_by(
                    owner_id=owner_id, google_event_id=event.get("id")
                ).delete()
                for linked_task in db.query(Task).filter_by(
                    owner_id=owner_id, google_event_id=event.get("id")
                ).all():
                    linked_task.google_event_id = None
                    linked_task.google_sync_suppressed = True
                continue
            begin, finish = event.get("start", {}), event.get("end", {})
            all_day = "date" in begin
            local_date = date.fromisoformat(begin["date"]) if all_day else datetime.fromisoformat(begin["dateTime"].replace("Z", "+00:00")).date()
            starts = None if all_day else datetime.fromisoformat(begin["dateTime"].replace("Z", "+00:00"))
            ends = None if all_day else datetime.fromisoformat(finish["dateTime"].replace("Z", "+00:00"))
            cached = db.query(CalendarEventCache).filter_by(owner_id=owner_id, google_event_id=event["id"]).first()
            updated = datetime.fromisoformat(event["updated"].replace("Z", "+00:00")) if event.get("updated") else None
            if not cached:
                cached = CalendarEventCache(owner_id=owner_id, google_event_id=event["id"])
                db.add(cached)
            cached.title = event.get("summary", "Untitled event")
            cached.starts_at_utc, cached.ends_at_utc = starts, ends
            cached.local_start_date = local_date
            cached.local_end_date = date.fromisoformat(finish["date"]) if all_day else ends.date()
            cached.timezone_name = begin.get("timeZone")
            cached.is_all_day, cached.google_updated_at_utc = all_day, updated
            task_id = event.get("extendedProperties", {}).get("private", {}).get("taskflowTaskId")
            task = db.query(Task).filter_by(id=int(task_id), owner_id=owner_id).first() if task_id and task_id.isdigit() else None
            if task and connection.sync_enabled:
                task.google_event_id = event["id"]
                google_time = updated or datetime.min.replace(tzinfo=timezone.utc)
                task_time = task.schedule_updated_at_utc
                if task_time and task_time.tzinfo is None:
                    task_time = task_time.replace(tzinfo=timezone.utc)
                if task_time and google_time >= task_time:
                    task.title = cached.title
                    task.is_all_day = all_day
                    task.local_due_date = local_date
                    task.due_at_utc = starts
                    task.duration_minutes = None if all_day or not starts or not ends else max(1, int((ends-starts).total_seconds() // 60))
                    task.schedule_updated_at_utc = google_time
        db.commit()
        if connection.sync_enabled:
            tasks = db.query(Task).filter(Task.owner_id == owner_id, Task.done.is_(False),
                Task.local_due_date >= start, Task.local_due_date <= end,
                Task.google_sync_suppressed.is_(False)).all()
            for task in tasks:
                event = google_calendar.upsert_task_event(connection, task)
                if event:
                    task.google_event_id = event["id"]
                    db.commit()
        return {"synced": len(items), "sync_enabled": connection.sync_enabled}
    except Exception as exc:
        db.rollback()
        raise HTTPException(status_code=502, detail=f"Calendar sync failed: {str(exc)[:180]}")
