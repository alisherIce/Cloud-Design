import base64, hashlib, hmac, json, os, secrets, time
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel
from sqlalchemy import Column, Integer, String, create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./users.db")
SECRET_KEY = os.getenv("SECRET_KEY", "dev-secret-change-me")

kwargs = {"connect_args": {"check_same_thread": False}} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, pool_pre_ping=True, **kwargs)
SessionLocal = sessionmaker(bind=engine, autoflush=False)
Base = declarative_base()


class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True)
    username = Column(String(50), unique=True, nullable=False)
    pw_hash = Column(String(200), nullable=False)


def init_db():
    # Postgres may still be starting (or another replica is creating the tables): retry.
    for _ in range(30):
        try:
            Base.metadata.create_all(engine)
            return
        except Exception:
            time.sleep(2)
    raise RuntimeError("database not reachable")


@asynccontextmanager
async def lifespan(app):
    init_db()
    yield


app = FastAPI(title="TaskFlow users service", lifespan=lifespan)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def hash_pw(pw, salt=None):
    salt = salt or secrets.token_hex(8)
    h = hashlib.pbkdf2_hmac("sha256", pw.encode(), salt.encode(), 100_000).hex()
    return f"{salt}${h}"


def check_pw(pw, stored):
    salt, _ = stored.split("$")
    return hmac.compare_digest(hash_pw(pw, salt), stored)


def make_token(uid, username, ttl=3600):
    payload = base64.urlsafe_b64encode(
        json.dumps({"uid": uid, "u": username, "exp": int(time.time()) + ttl}).encode()
    ).decode()
    sig = hmac.new(SECRET_KEY.encode(), payload.encode(), hashlib.sha256).hexdigest()
    return f"{payload}.{sig}"


def read_token(token):
    try:
        payload, sig = token.split(".")
        good = hmac.new(SECRET_KEY.encode(), payload.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, good):
            return None
        data = json.loads(base64.urlsafe_b64decode(payload))
        return data if data["exp"] > time.time() else None
    except Exception:
        return None


class Credentials(BaseModel):
    username: str
    password: str


@app.get("/healthz")
def healthz():
    return {"status": "ok"}


@app.post("/register", status_code=201)
def register(c: Credentials, db=Depends(get_db)):
    if len(c.username) < 3 or len(c.password) < 4:
        raise HTTPException(400, "username >= 3 chars, password >= 4 chars")
    if db.query(User).filter_by(username=c.username).first():
        raise HTTPException(409, "username taken")
    u = User(username=c.username, pw_hash=hash_pw(c.password))
    db.add(u)
    db.commit()
    return {"id": u.id, "username": u.username}


@app.post("/login")
def login(c: Credentials, db=Depends(get_db)):
    u = db.query(User).filter_by(username=c.username).first()
    if not u or not check_pw(c.password, u.pw_hash):
        raise HTTPException(401, "bad credentials")
    return {"token": make_token(u.id, u.username), "username": u.username}


@app.get("/me")
def me(authorization: str = Header(None)):
    data = read_token(authorization[7:]) if authorization and authorization.startswith("Bearer ") else None
    if not data:
        raise HTTPException(401, "invalid token")
    return {"id": data["uid"], "username": data["u"]}
