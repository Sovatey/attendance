from datetime import date, datetime, time
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator


class AdminLogin(BaseModel):
    username: str = Field(min_length=1, max_length=80)
    password: str = Field(min_length=1, max_length=200)


class EmployeeCreate(BaseModel):
    employee_code: str = Field(min_length=1, max_length=40)
    full_name: str = Field(min_length=1, max_length=160)
    phone: str | None = None
    department: str | None = None
    schedule_id: int | None = None


class EmployeeUpdate(BaseModel):
    full_name: str | None = None
    phone: str | None = None
    department: str | None = None
    schedule_id: int | None = None
    status: str | None = None


class EmployeeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    employee_code: str
    full_name: str
    phone: str | None
    department: str | None
    schedule_id: int | None
    status: str
    face_registered: bool = False


class ScheduleCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    start_time: time
    end_time: time
    late_grace_minutes: int = Field(default=0, ge=0, le=240)
    break_minutes: int = Field(default=0, ge=0, le=600)


class QRScanIn(BaseModel):
    company_code: str = "default"


class FaceVerifyIn(BaseModel):
    session_token: str = Field(min_length=20, max_length=200)
    action: str = Field(pattern="^(check_in|check_out)$")
    challenge: Literal["blink", "turn_left", "turn_right"]
    frames: list[str] = Field(min_length=3, max_length=6)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)

    @field_validator("frames")
    @classmethod
    def validate_frame_sizes(cls, value: list[str]) -> list[str]:
        if any(not frame.startswith("data:image/jpeg;base64,") or len(frame) > 500_000 for frame in value):
            raise ValueError("Each verification frame must be a JPEG no larger than 500 KB")
        if sum(map(len, value)) > 2_400_000:
            raise ValueError("Verification frames are too large")
        return value


class AttendanceIn(BaseModel):
    verification_token: str = Field(min_length=20, max_length=200)


class CorrectionIn(BaseModel):
    check_in: datetime | None = None
    check_out: datetime | None = None
    reason: str = Field(min_length=5, max_length=1000)


class AdminOut(BaseModel):
    id: int
    username: str
    full_name: str
    role: str
