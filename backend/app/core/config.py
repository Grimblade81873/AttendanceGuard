"""Application settings loaded from environment variables."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Centralized environment-driven configuration for AttendanceGuard."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "AttendanceGuard"
    app_env: str = "development"
    api_prefix: str = "/api/v1"
    host: str = "0.0.0.0"
    port: int = 8000
    demo_mode: bool = True

    # Database (SQLite default; PostgreSQL-ready)
    database_url: str = "sqlite:///./data/proxyguard.db"

    # InsightFace / ArcFace settings (pretrained only, no LLM or custom training)
    insightface_model_pack: str = "buffalo_l"
    insightface_root: str = "~/.insightface"
    insightface_providers: str = "CPUExecutionProvider"
    face_det_width: int = 1280
    face_det_height: int = 1280
    face_det_thresh: float = 0.45
    face_match_threshold: float = Field(default=0.4, ge=0.0, le=1.0)
    face_tiled_detection: bool = True
    face_clahe_enhance: bool = True
    face_min_clarity_score: float = 0.68
    face_min_pixel_size: int = 34

    # Storage & Retention
    enroll_dir: str = "./sample_data/enroll"
    upload_dir: str = "./data/uploads"
    annotated_dir: str = "./data/annotated"
    photo_retention_hours: int = Field(default=24, ge=1)
    max_upload_mb: int = 15

    # Auth
    auth_provider: str = "local"  # local | oidc
    jwt_secret_key: str = "attendanceguard-dev-secret-change-in-production-32"
    JWT_ALGORITHM: str = "HS256"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 480

    # OIDC / OAuth2 SSO settings
    oidc_issuer_url: str = ""
    oidc_audience: str = ""
    oidc_jwks_url: str = ""
    oidc_client_id: str = ""
    oidc_role_claim: str = "role"
    oidc_default_role: str = "teacher"

    # Kent adapter settings
    kent_adapter: str = "csv"  # csv | api
    kent_csv_dir: str = "./sample_data/kent"
    kent_api_base_url: str = ""
    kent_api_token: str = ""
    kent_api_timeout_seconds: int = 15
    kent_field_mapping_file: str = "./config/kent_field_mapping.example.json"

    # Newton Portal connector & signed webhooks
    portal_base_url: str = ""
    portal_api_token: str = ""
    portal_institution_code: str = "NST"
    finalize_webhook_url: str = ""
    finalize_webhook_secret: str = "attendanceguard-webhook-secret-change-in-prod"
    finalize_webhook_timeout_seconds: int = 10

    # Portal embedding & theming (matched to Newton School of Technology colors)
    allowed_origins: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:4173,http://127.0.0.1:8000"
    allowed_frame_ancestors: str = "'self' http://localhost:5173 http://localhost:3000"
    portal_brand_name: str = "Newton School of Technology"
    portal_primary_color: str = "#0673F9"
    portal_accent_color: str = "#0E9F8E"
    portal_logo_url: str = "/nst-logo-alt.png"

    @property
    def providers_list(self) -> List[str]:
        return [p.strip() for p in self.insightface_providers.split(",") if p.strip()]

    @property
    def allowed_origins_list(self) -> List[str]:
        return [o.strip() for o in self.allowed_origins.split(",") if o.strip()]

    @property
    def insightface_root_path(self) -> Path:
        return Path(self.insightface_root).expanduser()

    def ensure_runtime_dirs(self) -> None:
        """Create required local storage directories for DB and temporary class photos."""
        if self.database_url.startswith("sqlite:///"):
            db_rel = self.database_url.removeprefix("sqlite:///")
            if db_rel and db_rel != ":memory:":
                Path(db_rel).parent.mkdir(parents=True, exist_ok=True)
        Path(self.upload_dir).mkdir(parents=True, exist_ok=True)
        Path(self.annotated_dir).mkdir(parents=True, exist_ok=True)


@lru_cache
def get_settings() -> Settings:
    return Settings()
