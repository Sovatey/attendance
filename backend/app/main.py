import csv, io, secrets, hashlib
from contextlib import asynccontextmanager
from datetime import datetime, date, time, timedelta, timezone
from zoneinfo import ZoneInfo
from fastapi import FastAPI, Depends, HTTPException, status, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse, Response
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session
from sqlalchemy import select, func
from sqlalchemy.exc import IntegrityError
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded
from jose import jwt
from cryptography.fernet import Fernet
from app.database import get_db
from app.core.config import settings
from app.core.security import hash_password, verify_password, create_access_token, decode_access_token, hash_token
from app.models.models import Admin, Employee, WorkSchedule, FaceTemplate, AttendanceRecord, AttendanceEvent, QRScanSession, AuditLog, RefreshToken, Holiday, utcnow
from app.schemas.schemas import AdminLogin, EmployeeCreate, EmployeeUpdate, EmployeeOut, ScheduleCreate, QRScanIn, FaceVerifyIn, AttendanceIn, CorrectionIn
from app.services.face_provider import get_face_provider
from app.services.telegram_service import send_notification

limiter = Limiter(key_func=get_remote_address, default_limits=["120/minute"])


@asynccontextmanager
async def lifespan(_: FastAPI):
    if settings.bootstrap_admin_username and settings.bootstrap_admin_password:
        from app.database import SessionLocal
        with SessionLocal() as db:
            if not db.scalar(select(Admin).where(Admin.username == settings.bootstrap_admin_username)):
                db.add(Admin(username=settings.bootstrap_admin_username, password_hash=hash_password(settings.bootstrap_admin_password), full_name="System Owner", role="owner"))
                db.commit()
    yield


app = FastAPI(title="Smart QR Face Attendance API", version="1.0.0", lifespan=lifespan)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_list, allow_credentials=True, allow_methods=["*"], allow_headers=["*"])
bearer = HTTPBearer(auto_error=False)
LOCAL_TZ = ZoneInfo(settings.company_timezone)


def admin_required(credentials: HTTPAuthorizationCredentials | None = Depends(bearer), db: Session = Depends(get_db)) -> Admin:
    if not credentials:
        raise HTTPException(401, "Authentication required")
    try:
        admin_id = decode_access_token(credentials.credentials)
    except ValueError:
        raise HTTPException(401, "Invalid or expired token")
    admin = db.get(Admin, admin_id)
    if not admin or not admin.is_active:
        raise HTTPException(401, "Administrator is inactive")
    return admin


def audit(db: Session, admin: Admin, action: str, description: str):
    db.add(AuditLog(admin_id=admin.id, action=action, description=description))


def is_expired(value: datetime) -> bool:
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value < utcnow()


def employee_payload(employee: Employee):
    return {"id": employee.id, "employee_code": employee.employee_code, "full_name": employee.full_name, "phone": employee.phone, "department": employee.department, "schedule_id": employee.schedule_id, "status": employee.status, "face_registered": bool(employee.face_template and employee.face_template.is_active)}


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.post("/api/auth/login")
@limiter.limit("10/minute")
def login(request: Request, payload: AdminLogin, db: Session = Depends(get_db)):
    admin = db.scalar(select(Admin).where(Admin.username == payload.username))
    if not admin or not admin.is_active or not verify_password(payload.password, admin.password_hash):
        raise HTTPException(401, "Invalid username or password")
    refresh_raw = secrets.token_urlsafe(48)
    db.add(RefreshToken(token_hash=hash_token(refresh_raw), admin_id=admin.id, expires_at=utcnow() + timedelta(days=settings.refresh_token_days)))
    db.commit()
    return {"access_token": create_access_token(admin.id), "refresh_token": refresh_raw, "token_type": "bearer", "admin": {"id": admin.id, "username": admin.username, "full_name": admin.full_name, "role": admin.role}}


@app.post("/api/auth/refresh")
def refresh(payload: dict, db: Session = Depends(get_db)):
    raw = payload.get("refresh_token", "")
    token = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == hash_token(raw)))
    if not token or token.revoked_at or is_expired(token.expires_at):
        raise HTTPException(401, "Invalid refresh token")
    token.revoked_at = utcnow()
    replacement = secrets.token_urlsafe(48)
    db.add(RefreshToken(token_hash=hash_token(replacement), admin_id=token.admin_id, expires_at=utcnow() + timedelta(days=settings.refresh_token_days)))
    db.commit()
    return {"access_token": create_access_token(token.admin_id), "refresh_token": replacement, "token_type": "bearer"}


@app.post("/api/auth/logout")
def logout(payload: dict, db: Session = Depends(get_db), admin: Admin = Depends(admin_required)):
    token = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == hash_token(payload.get("refresh_token", "")), RefreshToken.admin_id == admin.id))
    if token:
        token.revoked_at = utcnow(); db.commit()
    return {"ok": True}


@app.get("/api/auth/me")
def me(admin: Admin = Depends(admin_required)):
    return {"id": admin.id, "username": admin.username, "full_name": admin.full_name, "role": admin.role}


@app.get("/api/employees")
def employees(search: str | None = None, department: str | None = None, offset: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=100), db: Session = Depends(get_db), _: Admin = Depends(admin_required)):
    q = select(Employee)
    if search: q = q.where((Employee.full_name.ilike(f"%{search}%")) | (Employee.employee_code.ilike(f"%{search}%")))
    if department: q = q.where(Employee.department == department)
    total = db.scalar(select(func.count()).select_from(q.subquery()))
    items = db.scalars(q.order_by(Employee.full_name).offset(offset).limit(limit)).all()
    return {"items": [employee_payload(x) for x in items], "total": total, "offset": offset, "limit": limit}


@app.post("/api/employees", status_code=201)
def create_employee(payload: EmployeeCreate, db: Session = Depends(get_db), admin: Admin = Depends(admin_required)):
    if db.scalar(select(Employee).where(Employee.employee_code == payload.employee_code)):
        raise HTTPException(409, "Employee code already exists")
    item = Employee(**payload.model_dump()); db.add(item); db.flush(); audit(db, admin, "employee.create", f"Created employee {item.employee_code}"); db.commit(); db.refresh(item)
    return employee_payload(item)


@app.get("/api/employees/{employee_id}")
def get_employee(employee_id: int, db: Session = Depends(get_db), _: Admin = Depends(admin_required)):
    item = db.get(Employee, employee_id)
    if not item: raise HTTPException(404, "Employee not found")
    return employee_payload(item)


@app.put("/api/employees/{employee_id}")
def update_employee(employee_id: int, payload: EmployeeUpdate, db: Session = Depends(get_db), admin: Admin = Depends(admin_required)):
    item = db.get(Employee, employee_id)
    if not item: raise HTTPException(404, "Employee not found")
    for k, v in payload.model_dump(exclude_unset=True).items(): setattr(item, k, v)
    audit(db, admin, "employee.update", f"Updated employee {item.employee_code}"); db.commit(); return employee_payload(item)


@app.delete("/api/employees/{employee_id}")
def deactivate_employee(employee_id: int, db: Session = Depends(get_db), admin: Admin = Depends(admin_required)):
    item = db.get(Employee, employee_id)
    if not item: raise HTTPException(404, "Employee not found")
    item.status = "inactive"; audit(db, admin, "employee.deactivate", f"Deactivated employee {item.employee_code}"); db.commit(); return {"ok": True}


@app.post("/api/employees/{employee_id}/register-face")
async def register_face(employee_id: int, payload: dict, db: Session = Depends(get_db), admin: Admin = Depends(admin_required)):
    item = db.get(Employee, employee_id)
    if not item or item.status != "active": raise HTTPException(404, "Active employee not found")
    if not payload.get("consent"): raise HTTPException(400, "Informed employee consent is required")
    result = await get_face_provider().register(payload.get("image_data", ""))
    if not result.verified or not result.template: raise HTTPException(503, result.reason or "Face provider could not register a usable face")
    if not settings.biometric_encryption_key: raise HTTPException(503, "Biometric encryption key is not configured")
    try: encrypted = Fernet(settings.biometric_encryption_key.encode()).encrypt(result.template)
    except Exception: raise HTTPException(503, "Biometric encryption key is invalid")
    template = db.scalar(select(FaceTemplate).where(FaceTemplate.employee_id == item.id))
    if template: template.encrypted_template = encrypted; template.model_version = result.model_version; template.is_active = True
    else: db.add(FaceTemplate(employee_id=item.id, encrypted_template=encrypted, model_version=result.model_version))
    audit(db, admin, "face.register", f"Registered face template for {item.employee_code}"); db.commit(); return {"ok": True, "model_version": result.model_version}


@app.delete("/api/employees/{employee_id}/face-template")
def delete_face(employee_id: int, db: Session = Depends(get_db), admin: Admin = Depends(admin_required)):
    template = db.scalar(select(FaceTemplate).where(FaceTemplate.employee_id == employee_id))
    if template: db.delete(template)
    audit(db, admin, "face.delete", f"Deleted face template for employee {employee_id}"); db.commit(); return {"ok": True}


@app.get("/api/schedules")
def schedules(db: Session = Depends(get_db), _: Admin = Depends(admin_required)):
    return db.scalars(select(WorkSchedule).order_by(WorkSchedule.name)).all()


@app.post("/api/schedules", status_code=201)
def create_schedule(payload: ScheduleCreate, db: Session = Depends(get_db), admin: Admin = Depends(admin_required)):
    item = WorkSchedule(**payload.model_dump()); db.add(item); db.flush(); audit(db, admin, "schedule.create", item.name); db.commit(); db.refresh(item); return item


@app.put("/api/schedules/{schedule_id}")
def update_schedule(schedule_id: int, payload: ScheduleCreate, db: Session = Depends(get_db), admin: Admin = Depends(admin_required)):
    item = db.get(WorkSchedule, schedule_id)
    if not item: raise HTTPException(404, "Schedule not found")
    for k, v in payload.model_dump().items(): setattr(item, k, v)
    audit(db, admin, "schedule.update", item.name); db.commit(); return item


@app.delete("/api/schedules/{schedule_id}")
def delete_schedule(schedule_id: int, db: Session = Depends(get_db), admin: Admin = Depends(admin_required)):
    item = db.get(WorkSchedule, schedule_id)
    if not item: raise HTTPException(404, "Schedule not found")
    item.is_active = False; audit(db, admin, "schedule.deactivate", item.name); db.commit(); return {"ok": True}


@app.get("/api/holidays")
def list_holidays(start_date: date | None = None, end_date: date | None = None, db: Session = Depends(get_db), _: Admin = Depends(admin_required)):
    q = select(Holiday)
    if start_date: q = q.where(Holiday.holiday_date >= start_date)
    if end_date: q = q.where(Holiday.holiday_date <= end_date)
    return db.scalars(q.order_by(Holiday.holiday_date)).all()


@app.post("/api/holidays", status_code=201)
def create_holiday(payload: dict, db: Session = Depends(get_db), admin: Admin = Depends(admin_required)):
    try:
        holiday_date = date.fromisoformat(payload.get("holiday_date", ""))
        name = str(payload.get("name", "")).strip()
        if not name or len(name) > 160: raise ValueError
    except (TypeError, ValueError): raise HTTPException(422, "A valid holiday_date and name are required")
    if db.scalar(select(Holiday).where(Holiday.holiday_date == holiday_date)): raise HTTPException(409, "A holiday already exists on this date")
    item = Holiday(holiday_date=holiday_date, name=name); db.add(item); audit(db, admin, "holiday.create", f"{holiday_date}: {name}"); db.commit(); db.refresh(item); return item


@app.delete("/api/holidays/{holiday_id}")
def delete_holiday(holiday_id: int, db: Session = Depends(get_db), admin: Admin = Depends(admin_required)):
    item = db.get(Holiday, holiday_id)
    if not item: raise HTTPException(404, "Holiday not found")
    audit(db, admin, "holiday.delete", f"{item.holiday_date}: {item.name}"); db.delete(item); db.commit(); return {"ok": True}


@app.post("/api/attendance/scan")
@limiter.limit("20/minute")
def scan_qr(request: Request, payload: QRScanIn, db: Session = Depends(get_db)):
    if payload.company_code != "default": raise HTTPException(400, "Invalid company")
    challenge = secrets.choice(["blink", "turn_left", "turn_right"])
    expires_at = utcnow() + timedelta(minutes=settings.attendance_session_minutes)
    session = QRScanSession(token_hash=hash_token(secrets.token_urlsafe(32)), expires_at=expires_at)
    db.add(session); db.flush()
    raw = jwt.encode({"sid": session.id, "challenge": challenge, "exp": expires_at, "type": "qr"}, settings.jwt_secret, algorithm="HS256")
    session.token_hash = hash_token(raw); db.commit()
    return {"session_token": raw, "expires_at": expires_at.isoformat(), "challenge": challenge}


@app.post("/api/attendance/verify-face")
@limiter.limit("8/minute")
async def verify_face(request: Request, payload: FaceVerifyIn, db: Session = Depends(get_db)):
    try:
        qr_claims = jwt.decode(payload.session_token, settings.jwt_secret, algorithms=["HS256"])
    except Exception:
        raise HTTPException(400, "QR session is invalid or expired")
    if qr_claims.get("type") != "qr" or qr_claims.get("challenge") != payload.challenge:
        raise HTTPException(400, "Liveness challenge does not match this attendance session")
    session = db.scalar(select(QRScanSession).where(QRScanSession.id == int(qr_claims["sid"]), QRScanSession.token_hash == hash_token(payload.session_token)))
    if not session or session.used_at or is_expired(session.expires_at): raise HTTPException(400, "QR session expired or already used")
    templates = []
    if settings.biometric_encryption_key:
        try:
            cipher = Fernet(settings.biometric_encryption_key.encode())
            for record in db.scalars(select(FaceTemplate).where(FaceTemplate.is_active.is_(True))): templates.append((record.employee_id, cipher.decrypt(record.encrypted_template)))
        except Exception: raise HTTPException(503, "Biometric storage cannot be decrypted")
    result = await get_face_provider().verify(payload.frames, payload.challenge, templates)
    if not result.verified or not result.live or not result.employee_id:
        failed_employee_id = result.employee_id if result.employee_id and db.get(Employee, result.employee_id) else None
        db.add(AttendanceEvent(employee_id=failed_employee_id, event_type=payload.action, verification_status="failed", failure_reason=result.reason or "Verification failed")); db.commit()
        raise HTTPException(401, result.reason or "Face/liveness verification failed")
    employee = db.get(Employee, result.employee_id)
    if not employee or employee.status != "active": raise HTTPException(401, "Employee is inactive")
    # GPS is a risk signal only; a missing location does not identify a person.
    if settings.geofence_radius_meters and payload.latitude is not None and payload.longitude is not None:
        from math import radians, sin, cos, asin, sqrt
        lat1, lat2 = radians(payload.latitude), radians(settings.geofence_latitude or 0)
        dlat, dlon = lat2-lat1, radians((settings.geofence_longitude or 0)-payload.longitude)
        distance = 6371000 * 2 * asin(sqrt(sin(dlat/2)**2 + cos(lat1)*cos(lat2)*sin(dlon/2)**2))
        if distance > settings.geofence_radius_meters: raise HTTPException(403, "Outside the configured attendance area")
    verification_token = jwt.encode({"sub": str(employee.id), "sid": session.id, "action": payload.action, "exp": utcnow() + timedelta(minutes=2), "type": "verified"}, settings.jwt_secret, algorithm="HS256")
    return {"verification_token": verification_token, "employee_name": employee.full_name}


async def record_attendance(payload: AttendanceIn, action: str, db: Session):
    try: claims = jwt.decode(payload.verification_token, settings.jwt_secret, algorithms=["HS256"])
    except Exception: raise HTTPException(401, "Verification expired; please try again")
    if claims.get("type") != "verified" or claims.get("action") != action: raise HTTPException(401, "Verification token is invalid")
    emp = db.get(Employee, int(claims["sub"])); qr = db.get(QRScanSession, int(claims["sid"]))
    if not emp or emp.status != "active" or not qr or qr.used_at or is_expired(qr.expires_at): raise HTTPException(400, "Attendance session expired")
    now = utcnow(); local_date = now.astimezone(LOCAL_TZ).date()
    open_session = db.scalar(
        select(AttendanceRecord)
        .where(
            AttendanceRecord.employee_id == emp.id,
            AttendanceRecord.check_in.is_not(None),
            AttendanceRecord.check_out.is_(None),
        )
        .order_by(AttendanceRecord.check_in.desc())
        .limit(1)
    )
    if action == "check_in":
        if open_session:
            raise HTTPException(409, "Already checked in. Check out before checking in again.")
        prior_today = db.scalar(
            select(AttendanceRecord.id)
            .where(
                AttendanceRecord.employee_id == emp.id,
                AttendanceRecord.attendance_date == local_date,
                AttendanceRecord.check_in.is_not(None),
            )
            .limit(1)
        )
        schedule = db.get(WorkSchedule, emp.schedule_id) if emp.schedule_id else None
        local_now = now.astimezone(LOCAL_TZ)
        late = max(0, int((local_now.replace(tzinfo=None) - datetime.combine(local_date, schedule.start_time)).total_seconds() // 60) - schedule.late_grace_minutes) if schedule and not prior_today else 0
        record = AttendanceRecord(
            employee_id=emp.id,
            attendance_date=local_date,
            check_in=now,
            status="LATE" if late else "PRESENT",
            late_minutes=late,
        )
        db.add(record)
    else:
        record = open_session
        if not record:
            raise HTTPException(409, "Check-in is required before check-out.")
        record.check_out = now
        ci = record.check_in if record.check_in.tzinfo else record.check_in.replace(tzinfo=timezone.utc)
        # Each check-in/check-out pair is a separate work interval; time between
        # intervals is already excluded, so do not subtract the daily break again.
        record.working_minutes = max(0, int((now - ci).total_seconds() // 60))
    qr.used_at = now
    try:
        db.flush()
        db.add(AttendanceEvent(employee_id=emp.id, attendance_id=record.id, event_type=action, event_time=now, verification_status="verified"))
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "An open check-in already exists. Check out before checking in again.") from exc
    db.refresh(record)
    response = {"success": True, "employee_name": emp.full_name, "action": action, "recorded_at": now.isoformat(), "status": record.status, "working_minutes": record.working_minutes}
    label = "Check-in" if action == "check_in" else "Check-out"
    local_recorded = now.astimezone(LOCAL_TZ).strftime("%I:%M %p, %d %B %Y")
    await send_notification(f"🟢 Employee {label}\n\nEmployee: {emp.full_name}\nEmployee ID: {emp.employee_code}\nTime: {local_recorded}\nStatus: {record.status.title()}")
    return response


@app.post("/api/attendance/check-in")
@limiter.limit("10/minute")
async def check_in(request: Request, payload: AttendanceIn, db: Session = Depends(get_db)): return await record_attendance(payload, "check_in", db)


@app.post("/api/attendance/check-out")
@limiter.limit("10/minute")
async def check_out(request: Request, payload: AttendanceIn, db: Session = Depends(get_db)): return await record_attendance(payload, "check_out", db)


def attendance_json(record: AttendanceRecord):
    return {"id": record.id, "employee_id": record.employee_id, "employee_code": record.employee.employee_code, "employee_name": record.employee.full_name, "department": record.employee.department, "date": record.attendance_date.isoformat(), "check_in": record.check_in.isoformat() if record.check_in else None, "check_out": record.check_out.isoformat() if record.check_out else None, "working_minutes": record.working_minutes, "late_minutes": record.late_minutes, "status": record.status}


@app.get("/api/attendance/today")
def attendance_today(db: Session = Depends(get_db), _: Admin = Depends(admin_required)):
    today = datetime.now(LOCAL_TZ).date(); return [attendance_json(x) for x in db.scalars(select(AttendanceRecord).where(AttendanceRecord.attendance_date == today).order_by(AttendanceRecord.check_in.desc())).all()]


@app.get("/api/attendance")
def attendance_list(start_date: date | None = None, end_date: date | None = None, department: str | None = None, employee_id: int | None = None, status_filter: str | None = None, offset: int = Query(0, ge=0), limit: int = Query(100, ge=1, le=500), db: Session = Depends(get_db), _: Admin = Depends(admin_required)):
    q = select(AttendanceRecord).join(Employee)
    if start_date: q = q.where(AttendanceRecord.attendance_date >= start_date)
    if end_date: q = q.where(AttendanceRecord.attendance_date <= end_date)
    if department: q = q.where(Employee.department == department)
    if employee_id: q = q.where(Employee.id == employee_id)
    if status_filter: q = q.where(AttendanceRecord.status == status_filter.upper())
    return {"items": [attendance_json(x) for x in db.scalars(q.order_by(AttendanceRecord.attendance_date.desc()).offset(offset).limit(limit)).all()], "offset": offset, "limit": limit}


@app.get("/api/attendance/{attendance_id}")
def attendance_detail(attendance_id: int, db: Session = Depends(get_db), _: Admin = Depends(admin_required)):
    x = db.get(AttendanceRecord, attendance_id)
    if not x: raise HTTPException(404, "Attendance not found")
    result = attendance_json(x); result["events"] = [{"event_type": e.event_type, "event_time": e.event_time.isoformat(), "verification_status": e.verification_status, "failure_reason": e.failure_reason} for e in x.events]; return result


@app.put("/api/attendance/{attendance_id}/correction")
def correct_attendance(attendance_id: int, payload: CorrectionIn, db: Session = Depends(get_db), admin: Admin = Depends(admin_required)):
    item = db.get(AttendanceRecord, attendance_id)
    if not item: raise HTTPException(404, "Attendance not found")
    before = {"check_in": item.check_in.isoformat() if item.check_in else None, "check_out": item.check_out.isoformat() if item.check_out else None}
    def normalize_timestamp(value: datetime) -> datetime:
        return value.replace(tzinfo=LOCAL_TZ).astimezone(timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)
    if payload.check_in is not None: item.check_in = normalize_timestamp(payload.check_in)
    if payload.check_out is not None: item.check_out = normalize_timestamp(payload.check_out)
    checkin = item.check_in.replace(tzinfo=timezone.utc) if item.check_in and item.check_in.tzinfo is None else item.check_in
    checkout = item.check_out.replace(tzinfo=timezone.utc) if item.check_out and item.check_out.tzinfo is None else item.check_out
    if checkin and checkout and checkout < checkin: raise HTTPException(400, "Check-out cannot be before check-in")
    if checkin and checkout: item.working_minutes = max(0, int((checkout-checkin).total_seconds()//60))
    audit(db, admin, "attendance.correct", f"Attendance {item.id}: {before} -> corrected; reason: {payload.reason}"); db.commit(); return attendance_json(item)


@app.get("/api/dashboard")
def dashboard(db: Session = Depends(get_db), _: Admin = Depends(admin_required)):
    today = datetime.now(LOCAL_TZ).date(); active = db.scalar(select(func.count()).select_from(Employee).where(Employee.status == "active")) or 0
    records = db.scalars(select(AttendanceRecord).where(AttendanceRecord.attendance_date == today)).all()
    present = len({x.employee_id for x in records if x.check_in})
    late = len({x.employee_id for x in records if x.status == "LATE"})
    working = len({x.employee_id for x in records if x.check_in and not x.check_out})
    return {"total_employees": active, "present_today": present, "absent_today": 0, "late_today": late, "currently_working": working, "today": [attendance_json(x) for x in records]}


@app.get("/api/reports/daily")
def report_daily(report_date: date = Query(default_factory=lambda: datetime.now(LOCAL_TZ).date()), db: Session = Depends(get_db), _: Admin = Depends(admin_required)):
    items = db.scalars(select(AttendanceRecord).where(AttendanceRecord.attendance_date == report_date)).all(); return {"date": report_date.isoformat(), "items": [attendance_json(x) for x in items]}


@app.get("/api/reports/weekly")
def report_weekly(start_date: date = Query(default_factory=lambda: datetime.now(LOCAL_TZ).date()-timedelta(days=6)), db: Session = Depends(get_db), _: Admin = Depends(admin_required)):
    end = start_date + timedelta(days=6); items = db.scalars(select(AttendanceRecord).where(AttendanceRecord.attendance_date.between(start_date, end))).all(); return {"start_date": start_date, "end_date": end, "items": [attendance_json(x) for x in items]}


@app.get("/api/reports/monthly")
def report_monthly(year: int = Query(default_factory=lambda: datetime.now(LOCAL_TZ).year), month: int = Query(default_factory=lambda: datetime.now(LOCAL_TZ).month, ge=1, le=12), db: Session = Depends(get_db), _: Admin = Depends(admin_required)):
    start = date(year, month, 1); end = date(year+int(month==12), month%12+1, 1)-timedelta(days=1); items = db.scalars(select(AttendanceRecord).where(AttendanceRecord.attendance_date.between(start, end))).all(); return {"start_date": start, "end_date": end, "items": [attendance_json(x) for x in items]}


@app.get("/api/reports/export")
def export_report(format: str = Query(pattern="^(csv|xlsx|pdf)$"), start_date: date | None = None, end_date: date | None = None, db: Session = Depends(get_db), _: Admin = Depends(admin_required)):
    q = select(AttendanceRecord)
    if start_date: q = q.where(AttendanceRecord.attendance_date >= start_date)
    if end_date: q = q.where(AttendanceRecord.attendance_date <= end_date)
    data = [["Employee ID", "Employee name", "Department", "Date", "Check-in", "Check-out", "Working hours", "Late minutes", "Attendance status"]]
    for x in db.scalars(q.order_by(AttendanceRecord.attendance_date, AttendanceRecord.employee_id)).all():
        row = attendance_json(x); data.append([row["employee_code"], row["employee_name"], row["department"] or "", row["date"], row["check_in"] or "", row["check_out"] or "", round(row["working_minutes"]/60, 2), row["late_minutes"], row["status"]])
    output = io.BytesIO()
    if format == "csv":
        text = io.StringIO(); writer = csv.writer(text); writer.writerows(data); return Response(text.getvalue(), media_type="text/csv", headers={"Content-Disposition": "attachment; filename=attendance.csv"})
    if format == "xlsx":
        from openpyxl import Workbook
        wb = Workbook(); ws = wb.active; ws.title = "Attendance"
        for row in data: ws.append(row)
        wb.save(output); mime = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"; name = "attendance.xlsx"
    else:
        from reportlab.lib.pagesizes import A4, landscape
        from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
        from reportlab.lib import colors
        from reportlab.lib.styles import getSampleStyleSheet
        doc = SimpleDocTemplate(output, pagesize=landscape(A4)); table = Table(data, repeatRows=1); table.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,0),colors.HexColor("#173b5e")),("TEXTCOLOR",(0,0),(-1,0),colors.white),("GRID",(0,0),(-1,-1),0.3,colors.grey),("FONTSIZE",(0,0),(-1,-1),7)])); doc.build([Paragraph(settings.company_name, getSampleStyleSheet()["Title"]), Paragraph("Attendance report", getSampleStyleSheet()["Heading2"]), table]); mime="application/pdf"; name="attendance.pdf"
    output.seek(0); return StreamingResponse(output, media_type=mime, headers={"Content-Disposition": f"attachment; filename={name}"})


@app.get("/api/settings")
def get_settings(_: Admin = Depends(admin_required)):
    return {"company_name": settings.company_name, "company_timezone": settings.company_timezone, "face_provider": settings.face_provider, "geofence_enabled": bool(settings.geofence_radius_meters), "telegram_configured": bool(settings.telegram_bot_token and settings.telegram_owner_chat_ids)}


@app.put("/api/settings")
def update_settings(payload: dict, admin: Admin = Depends(admin_required), db: Session = Depends(get_db)):
    audit(db, admin, "settings.update", "Settings change requested: " + ",".join(sorted(payload.keys()))); db.commit()
    return {"message": "Runtime settings are managed through backend environment variables", "settings": get_settings(admin)}


@app.post("/api/settings/telegram-test")
async def telegram_test(_: Admin = Depends(admin_required)):
    ok = await send_notification("✅ Smart Attendance test notification"); return {"success": ok}


@app.get("/api/qr/image")
def qr_image(_: Admin = Depends(admin_required)):
    import qrcode
    from app.core.config import settings as cfg
    target = settings.public_attendance_url
    qr = qrcode.make(target); output=io.BytesIO(); qr.save(output, format="PNG"); output.seek(0); return StreamingResponse(output, media_type="image/png", headers={"Content-Disposition":"attachment; filename=attendance-qr.png"})


@app.get("/api/qr/poster")
def qr_poster(_: Admin = Depends(admin_required)):
    import qrcode
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas
    from reportlab.lib.utils import ImageReader
    qr_io=io.BytesIO(); qrcode.make(settings.public_attendance_url).save(qr_io, format="PNG"); qr_io.seek(0)
    pdf=io.BytesIO(); c=canvas.Canvas(pdf, pagesize=A4); w,h=A4; c.setFont("Helvetica-Bold",24); c.drawCentredString(w/2,h-90,settings.company_name); c.setFont("Helvetica",18); c.drawCentredString(w/2,h-130,"Scan to record attendance"); c.drawImage(ImageReader(qr_io),w/2-120,h/2-120,width=240,height=240); c.setFont("Helvetica",13); c.drawCentredString(w/2,h/2-155,"Choose Check In or Check Out and verify your face"); c.save(); pdf.seek(0); return StreamingResponse(pdf, media_type="application/pdf", headers={"Content-Disposition":"attachment; filename=attendance-poster.pdf"})
