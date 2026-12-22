"""Request and response schemas for /api/v1."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class UserSummary(BaseModel):
    id: int
    email: str
    full_name: str
    role: str
    provider: str = "local"


class LoginRequest(BaseModel):
    email: str
    password: str


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserSummary


class StudentEmbeddingSummary(BaseModel):
    roll_no: str
    name: str
    embedding_dim: int
    template_count: int = 1
    model_name: str
    enrolled_at: datetime


class RetakeZoneOut(BaseModel):
    zone_id: str
    label: str
    bbox_norm: List[float]
    affected_faces: int
    reason: str
    instruction: str


class ScanQualityOut(BaseModel):
    faces_detected: int
    readable_faces: int
    low_clarity_faces: int
    matched_faces: int
    unmatched_unknown_faces: int
    readability_percent: int
    retake_recommended: bool
    guidance_message: str
    retake_zones: List[RetakeZoneOut]
    flat_room_tips: List[str]


class SessionStudentOut(BaseModel):
    roll_no: str
    student_name: str
    kent_status: str
    seen_in_photo: bool
    confidence: Optional[float] = None
    bbox: Optional[List[int]] = None
    category: str
    decision: str
    decision_note: Optional[str] = None
    decided_at: Optional[datetime] = None


class UnknownFaceOut(BaseModel):
    face_index: int
    bbox: List[int]
    det_score: float
    best_similarity: float


class SessionSummaryOut(BaseModel):
    id: str
    course_code: str
    course_name: str
    section: Optional[str] = None
    room: Optional[str] = None
    teacher_id: int
    teacher_name: str
    scheduled_at: datetime
    status: str
    kent_present_count: int
    seen_in_class_count: int
    flagged_count: int
    missed_scan_count: int
    unknown_face_count: int
    pending_flags_count: int
    has_photo: bool
    photo_deleted_at: Optional[datetime] = None
    photo_expires_at: Optional[datetime] = None
    finalized_at: Optional[datetime] = None
    webhook_status: Optional[str] = None


class SessionDetailOut(SessionSummaryOut):
    image_width: Optional[int] = None
    image_height: Optional[int] = None
    match_threshold_used: Optional[float] = None
    photo_url: Optional[str] = None
    annotated_url: Optional[str] = None
    no_faces_found: bool = False
    scan_quality: Optional[ScanQualityOut] = None
    student_records: List[SessionStudentOut]
    unknown_faces: List[UnknownFaceOut]


class CreateSessionRequest(BaseModel):
    id: Optional[str] = None
    course_code: str
    course_name: str
    section: Optional[str] = None
    room: Optional[str] = None
    scheduled_at: Optional[datetime] = None
    sync_from_kent: bool = True


class DecisionRequest(BaseModel):
    decision: str = Field(pattern="^(approved|rejected|pending)$")
    note: Optional[str] = Field(default=None, max_length=500)


class FinalizeRequest(BaseModel):
    acknowledge_pending: bool = True


class AuditLogOut(BaseModel):
    id: int
    timestamp: datetime
    actor_email: str
    actor_role: str
    action: str
    session_id: Optional[str] = None
    target_roll_no: Optional[str] = None
    details: Dict[str, Any]


class SettingsOut(BaseModel):
    face_match_threshold: float
    photo_retention_hours: int
    face_tiled_detection: bool
    face_det_width: int
    face_det_height: int
    kent_adapter: str
    auth_provider: str
    demo_mode: bool


class UpdateSettingsRequest(BaseModel):
    face_match_threshold: Optional[float] = Field(default=None, ge=0.1, le=0.95)
    photo_retention_hours: Optional[int] = Field(default=None, ge=1, le=720)
    face_tiled_detection: Optional[bool] = None


class WeeklyBucketOut(BaseModel):
    day: str
    date: str
    verified: int
    flagged: int
    missed_scan: int


class TrendPointOut(BaseModel):
    label: str
    session_id: str
    course_code: str
    attendance_rate: float
    flag_rate: float
    kent_present: int
    seen_in_class: int
    flagged: int


class HistorySummaryOut(BaseModel):
    today_sessions: List[SessionSummaryOut]
    weekly_series: List[WeeklyBucketOut]
    trend_series: List[TrendPointOut]
    totals: Dict[str, int]


class ThemeConfigOut(BaseModel):
    app_name: str
    brand_name: str
    primary_color: str
    accent_color: str
    logo_url: str
    demo_mode: bool
    auth_provider: str


class PurgeResultOut(BaseModel):
    sessions_cleaned: int
    files_deleted: int


class CameraOut(BaseModel):
    id: int
    name: str
    room: str
    camera_type: str
    stream_url: str
    username: Optional[str] = None
    is_active: bool
    last_status: str
    last_captured_at: Optional[datetime] = None


class CreateCameraRequest(BaseModel):
    name: str = Field(min_length=2, max_length=128)
    room: str = Field(min_length=1, max_length=64)
    camera_type: str = Field(default="rtsp_cctv", pattern="^(rtsp_cctv|http_snapshot|webcam_kiosk|demo_cctv)$")
    stream_url: str = Field(min_length=1, max_length=512)
    username: Optional[str] = None


class CameraTestOut(BaseModel):
    ok: bool
    status: str
    detail: str
    resolution: Optional[str] = None


class PortalConfigOut(BaseModel):
    institution_code: str
    portal_base_url: str
    portal_token_configured: bool
    kent_adapter: str
    kent_api_base_url: str
    auth_provider: str
    oidc_issuer_url: str
    oidc_client_id: str
    finalize_webhook_url: str
    demo_mode: bool
    status: str


class UpdatePortalConfigRequest(BaseModel):
    portal_base_url: Optional[str] = None
    portal_api_token: Optional[str] = None
    portal_institution_code: Optional[str] = None
    kent_adapter: Optional[str] = Field(default=None, pattern="^(csv|api)$")
    kent_api_base_url: Optional[str] = None
    auth_provider: Optional[str] = Field(default=None, pattern="^(local|oidc)$")
    oidc_issuer_url: Optional[str] = None
    oidc_client_id: Optional[str] = None
    finalize_webhook_url: Optional[str] = None


class PortalCheckItemOut(BaseModel):
    name: str
    status: str
    detail: str


class PortalTestOut(BaseModel):
    ok: bool
    checked_at: str
    checks: List[PortalCheckItemOut]


class PortalSyncOut(BaseModel):
    synced: bool
    session_id: Optional[str] = None
    sessions_updated: int
    students_synced: int
    detail: str


class PortalPushOut(BaseModel):
    ok: bool
    session_id: str
    webhook_status: Optional[str] = None
    detail: str
