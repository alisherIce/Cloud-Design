import os
from datetime import datetime, timezone
from urllib.parse import urlencode

import requests
from cryptography.fernet import Fernet
from google.auth.transport.requests import AuthorizedSession, Request
from google.oauth2.credentials import Credentials

SCOPES = [
    "https://www.googleapis.com/auth/calendar.events.readonly",
    "https://www.googleapis.com/auth/calendar.events.owned",
]
TOKEN_URL = "https://oauth2.googleapis.com/token"
API = "https://www.googleapis.com/calendar/v3"


def configured():
    if not (os.getenv("GOOGLE_CLIENT_ID") and os.getenv("GOOGLE_CLIENT_SECRET")):
        return False
    try:
        cipher()
        return True
    except RuntimeError:
        return False


def cipher():
    key = os.getenv("GOOGLE_TOKEN_ENCRYPTION_KEY", "")
    try:
        return Fernet(key.encode())
    except Exception as exc:
        raise RuntimeError("GOOGLE_TOKEN_ENCRYPTION_KEY must be a generated Fernet key") from exc


def authorization_url(state):
    redirect_uri = os.getenv("GOOGLE_REDIRECT_URI", "http://localhost:8082/api/calendar/google/callback")
    query = urlencode({
        "client_id": os.environ["GOOGLE_CLIENT_ID"], "redirect_uri": redirect_uri,
        "response_type": "code", "scope": " ".join(SCOPES), "access_type": "offline",
        "prompt": "consent", "include_granted_scopes": "true", "state": state,
    })
    return "https://accounts.google.com/o/oauth2/v2/auth?" + query


def exchange(code):
    response = requests.post(TOKEN_URL, data={
        "code": code, "client_id": os.environ["GOOGLE_CLIENT_ID"],
        "client_secret": os.environ["GOOGLE_CLIENT_SECRET"], "redirect_uri": os.getenv(
            "GOOGLE_REDIRECT_URI", "http://localhost:8082/api/calendar/google/callback"),
        "grant_type": "authorization_code",
    }, timeout=20)
    response.raise_for_status()
    return response.json()


def credentials(connection):
    refresh = cipher().decrypt(connection.encrypted_refresh_token.encode()).decode()
    creds = Credentials(None, refresh_token=refresh, token_uri=TOKEN_URL,
                        client_id=os.environ["GOOGLE_CLIENT_ID"],
                        client_secret=os.environ["GOOGLE_CLIENT_SECRET"], scopes=SCOPES)
    creds.refresh(Request())
    return creds


def request(connection):
    return AuthorizedSession(credentials(connection))


def list_events(connection, start, end):
    session = request(connection)
    items, token = [], None
    while True:
        response = session.get(f"{API}/calendars/primary/events", params={
            "timeMin": start, "timeMax": end, "singleEvents": "true",
            "showDeleted": "true", "orderBy": "startTime", "maxResults": 2500,
            **({"pageToken": token} if token else {}),
        }, timeout=30)
        response.raise_for_status()
        data = response.json()
        items.extend(data.get("items", []))
        token = data.get("nextPageToken")
        if not token:
            return items


def upsert_task_event(connection, task):
    session = request(connection)
    event = {"summary": task.title, "description": task.description or "",
             "extendedProperties": {"private": {"taskflowTaskId": str(task.id)}}}
    if task.is_all_day and task.local_due_date:
        from datetime import timedelta
        event["start"] = {"date": task.local_due_date.isoformat()}
        event["end"] = {"date": (task.local_due_date + timedelta(days=1)).isoformat()}
    elif task.due_at_utc:
        start = task.due_at_utc.astimezone(timezone.utc)
        from datetime import timedelta
        event["start"] = {"dateTime": start.isoformat().replace("+00:00", "Z")}
        event["end"] = {"dateTime": (start + timedelta(minutes=task.duration_minutes or 60)).isoformat().replace("+00:00", "Z")}
    else:
        return None
    if task.google_event_id:
        response = session.put(f"{API}/calendars/primary/events/{task.google_event_id}", json=event, timeout=30)
    else:
        response = session.post(f"{API}/calendars/primary/events", json=event, timeout=30)
    response.raise_for_status()
    return response.json()
