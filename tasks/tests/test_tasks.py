import base64, hashlib, hmac, json, os, tempfile, time
os.environ["DATABASE_URL"] = f"sqlite:///{tempfile.mkdtemp()}/t.db"
os.environ["SECRET_KEY"] = "test-secret"
from fastapi.testclient import TestClient
from app.main import app


def token(uid):
    p = base64.urlsafe_b64encode(json.dumps({"uid": uid, "u": "x", "exp": int(time.time()) + 60}).encode()).decode()
    return f"{p}." + hmac.new(b"test-secret", p.encode(), hashlib.sha256).hexdigest()


def h(uid):
    return {"Authorization": f"Bearer {token(uid)}"}


def test_crud_and_ownership():
    with TestClient(app) as c:
        assert c.get("/tasks").status_code == 401
        t = c.post("/tasks", json={"title": "learn k8s"}, headers=h(1)).json()
        assert c.get("/tasks", headers=h(1)).json()["tasks"][0]["title"] == "learn k8s"
        assert c.get("/tasks", headers=h(2)).json()["tasks"] == []
        assert c.patch(f"/tasks/{t['id']}", headers=h(2)).status_code == 404
        assert c.patch(f"/tasks/{t['id']}", headers=h(1)).json()["done"] is True
        assert c.delete(f"/tasks/{t['id']}", headers=h(1)).status_code == 204
        assert "served_by" in c.get("/info").json()
