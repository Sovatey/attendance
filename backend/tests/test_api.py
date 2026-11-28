from datetime import datetime, timedelta, timezone
import secrets
import pytest
from fastapi.testclient import TestClient
from jose import jwt
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from app.database import Base, get_db
from app.core.config import settings
from app.core.security import hash_password, hash_token
from app.main import app
from app.models.models import Admin, Employee, QRScanSession


@pytest.fixture()
def client():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    TestingSession = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    Base.metadata.create_all(engine)

    def override_db():
        db = TestingSession()
        try: yield db
        finally: db.close()

    app.dependency_overrides[get_db] = override_db
    with TestingSession() as db:
        db.add(Admin(username="owner", password_hash=hash_password("correct-horse"), full_name="Owner", role="owner")); db.commit()
    with TestClient(app) as test_client:
        yield test_client, TestingSession
    app.dependency_overrides.clear()
    Base.metadata.drop_all(engine)
    engine.dispose()


def test_admin_login_and_employee_management(client):
    http, _ = client
    assert http.get("/api/employees").status_code == 401
    result = http.post("/api/auth/login", json={"username":"owner", "password":"correct-horse"})
    assert result.status_code == 200
    token = result.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    created = http.post("/api/employees", headers=headers, json={"employee_code":"EMP-1", "full_name":"Dara Sok", "department":"Ops"})
    assert created.status_code == 201
    assert created.json()["full_name"] == "Dara Sok"
    duplicate = http.post("/api/employees", headers=headers, json={"employee_code":"EMP-1", "full_name":"Another"})
    assert duplicate.status_code == 409


def test_qr_expiration_replay_and_duplicate_checkin(client):
    http, TestingSession = client
    employee_id = None
    with TestingSession() as db:
        employee = Employee(employee_code="EMP-2", full_name="Nita", status="active"); db.add(employee); db.flush(); employee_id = employee.id
        expired = QRScanSession(token_hash=hash_token("expired-session-secret"), expires_at=datetime.now(timezone.utc)-timedelta(seconds=1))
        active_raw = secrets.token_urlsafe(32)
        active = QRScanSession(token_hash=hash_token(active_raw), expires_at=datetime.now(timezone.utc)+timedelta(minutes=5))
        db.add_all([expired, active]); db.commit(); active_id = active.id
    expired_res = http.post("/api/attendance/verify-face", json={"session_token":"expired-session-secret", "action":"check_in", "challenge":"blink", "frames":["data:image/jpeg;base64,AA=="]*3})
    assert expired_res.status_code == 400
    receipt = jwt.encode({"sub":str(employee_id), "sid":active_id, "action":"check_in", "exp":datetime.now(timezone.utc)+timedelta(minutes=2), "type":"verified"}, settings.jwt_secret, algorithm="HS256")
    first = http.post("/api/attendance/check-in", json={"verification_token":receipt})
    assert first.status_code == 200
    second = http.post("/api/attendance/check-in", json={"verification_token":receipt})
    assert second.status_code == 400  # QR session was consumed by the first successful write.
