import os, tempfile
os.environ["DATABASE_URL"] = f"sqlite:///{tempfile.mkdtemp()}/t.db"
from fastapi.testclient import TestClient
from app.main import app


def test_register_login_me():
    with TestClient(app) as c:
        assert c.get("/healthz").json() == {"status": "ok"}
        assert c.post("/register", json={"username": "ali", "password": "pass1"}).status_code == 201
        assert c.post("/register", json={"username": "ali", "password": "pass1"}).status_code == 409
        assert c.post("/login", json={"username": "ali", "password": "nope"}).status_code == 401
        tok = c.post("/login", json={"username": "ali", "password": "pass1"}).json()["token"]
        r = c.get("/me", headers={"Authorization": f"Bearer {tok}"})
        assert r.json()["username"] == "ali"
        assert c.get("/me").status_code == 401
