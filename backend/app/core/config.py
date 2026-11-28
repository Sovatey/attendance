from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_env: str = "development"
    database_url: str = "sqlite:///./attendance.db"
    jwt_secret: str = "unsafe-development-secret-change-me"
    biometric_encryption_key: str = ""
    access_token_minutes: int = 20
    refresh_token_days: int = 14
    cors_origins: str = "http://localhost:5173"
    company_name: str = "Your Company"
    company_timezone: str = "Asia/Phnom_Penh"
    public_attendance_url: str = "http://localhost:5173/attendance"
    attendance_session_minutes: int = 5
    face_provider: str = "disabled"
    face_provider_url: str = ""
    face_provider_api_key: str = ""
    face_detector_model_path: str = "models/face_detection_yunet_2023mar.onnx"
    face_recognition_model_path: str = "models/face_recognition_sface_2021dec.onnx"
    face_match_threshold: float = 0.363
    face_liveness_model_v2_path: str = "models/2.7_80x80_MiniFASNetV2.pth"
    face_liveness_model_v1se_path: str = "models/4_0_0_80x80_MiniFASNetV1SE.pth"
    face_liveness_threshold: float = 0.40
    telegram_bot_token: str = ""
    telegram_owner_chat_ids: str = ""
    geofence_latitude: float | None = None
    geofence_longitude: float | None = None
    geofence_radius_meters: int | None = None
    bootstrap_admin_username: str = ""
    bootstrap_admin_password: str = ""

    # Optional numeric settings are commonly left blank in .env.example.
    # Treat empty values as unset so Pydantic applies their None defaults.
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", case_sensitive=False, env_ignore_empty=True)

    @property
    def cors_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


settings = Settings()
