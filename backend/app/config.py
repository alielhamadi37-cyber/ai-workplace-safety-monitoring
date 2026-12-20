import math
from functools import lru_cache
from pathlib import Path
from typing import Optional

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """Application settings loaded from environment variables and optional .env file."""

    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str = Field(
        default="postgresql+psycopg://safety_user:safety_password@localhost:5432/safety_db",
        alias="DATABASE_URL",
    )
    cors_origins: str = Field(
        default="http://localhost:5173,http://127.0.0.1:5173",
        alias="CORS_ORIGINS",
    )

    ai_package_dir: Path = Field(
        default=PROJECT_ROOT / "ai" / "computer_vision_v1.0.0",
        alias="AI_PACKAGE_DIR",
    )
    ai_model_path: Path = Field(
        default=PROJECT_ROOT / "ai" / "computer_vision_v1.0.0" / "models" / "ppe_yolo11n_exp04_v1.0.0.pt",
        alias="AI_MODEL_PATH",
    )
    ai_python_executable: Optional[str] = Field(default=None, alias="AI_PYTHON_EXECUTABLE")
    ai_device: str = Field(default="auto", alias="AI_DEVICE")
    ai_processing_fps: float = Field(default=5.0, alias="AI_PROCESSING_FPS")
    ai_inference_enabled: bool = Field(default=False, alias="AI_INFERENCE_ENABLED")
    ai_allow_mock_inference: bool = Field(default=False, alias="AI_ALLOW_MOCK_INFERENCE")

    ai_output_dir: Path = Field(default=PROJECT_ROOT / "runtime" / "runs", alias="AI_OUTPUT_DIR")
    ai_upload_dir: Path = Field(default=PROJECT_ROOT / "runtime" / "uploads", alias="AI_UPLOAD_DIR")
    ai_max_upload_mb: int = Field(default=250, alias="AI_MAX_UPLOAD_MB")
    ai_max_video_seconds: float = Field(default=600.0, alias="AI_MAX_VIDEO_SECONDS")
    ai_worker_idle_timeout_seconds: int = Field(default=300, gt=0, alias="AI_WORKER_IDLE_TIMEOUT_SECONDS")
    ai_worker_startup_timeout_seconds: float = Field(default=120.0, gt=0, alias="AI_WORKER_STARTUP_TIMEOUT_SECONDS")
    ai_worker_processing_timeout_seconds: float = Field(default=3600.0, gt=0, alias="AI_WORKER_PROCESSING_TIMEOUT_SECONDS")
    ai_video_transcode_timeout_seconds: float = Field(default=900.0, gt=0, alias="AI_VIDEO_TRANSCODE_TIMEOUT_SECONDS")

    auto_create_tables: bool = Field(default=False, alias="AUTO_CREATE_TABLES")

    # Admin sign-in for the web dashboard (single operator account).
    admin_username: str = Field(default="admin", alias="ADMIN_USERNAME")
    admin_password: str = Field(default="siteguard", alias="ADMIN_PASSWORD")
    auth_secret_key: Optional[str] = Field(default=None, alias="AUTH_SECRET_KEY")
    auth_token_hours: float = Field(default=12.0, gt=0, alias="AUTH_TOKEN_HOURS")

    @field_validator("ai_processing_fps")
    @classmethod
    def validate_ai_processing_fps(cls, value: float) -> float:
        if not math.isfinite(value) or not math.isclose(value, 5.0, rel_tol=0.0, abs_tol=1e-9):
            raise ValueError("AI_PROCESSING_FPS is fixed at the validated 5.0 FPS.")
        return value

    @field_validator(
        "ai_worker_startup_timeout_seconds",
        "ai_worker_processing_timeout_seconds",
        "ai_video_transcode_timeout_seconds",
    )
    @classmethod
    def validate_finite_timeout(cls, value: float) -> float:
        if not math.isfinite(value) or value <= 0:
            raise ValueError("AI timeouts must be finite and greater than zero.")
        return value

    # Mandatory prototype restrictions for EXP04 v1.0.0 (enforced regardless of external overrides)
    @property
    def safety_policy(self) -> dict:
        return {
            "production_approved": False,
            "human_review_required": True,
            "automatic_alerts": False,
            "automatic_confirmation": False,
        }

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    def resolved_path(self, value: Path) -> Path:
        return value if value.is_absolute() else (PROJECT_ROOT / value).resolve()


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
