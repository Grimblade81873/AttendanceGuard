"""Relational models for AttendanceGuard (embeddings only, never raw student photos)."""

from __future__ import annotations

from datetime import datetime, timezone
import json
from typing import List, Optional

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(255), nullable=False)
    password_hash: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    role: Mapped[str] = mapped_column(String(32), default="teacher", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    sessions: Mapped[List["ClassSession"]] = relationship(
        "ClassSession",
        back_populates="teacher",
        foreign_keys="ClassSession.teacher_id",
    )


class StudentEmbedding(Base):
    """Stores student identity and ArcFace vectors only—never raw student photos."""

    __tablename__ = "student_embeddings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    roll_no: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    embedding_json: Mapped[str] = mapped_column(Text, nullable=False)
    extra_embeddings_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    embedding_dim: Mapped[int] = mapped_column(Integer, default=512, nullable=False)
    model_name: Mapped[str] = mapped_column(String(64), default="buffalo_l", nullable=False)
    enrolled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    def get_embedding(self) -> List[float]:
        return json.loads(self.embedding_json)

    def get_all_embeddings(self) -> List[List[float]]:
        primary = json.loads(self.embedding_json)
        extras = json.loads(self.extra_embeddings_json or "[]")
        return [primary, *extras]

    def set_embedding(self, vector: List[float]) -> None:
        self.embedding_json = json.dumps([float(v) for v in vector])
        self.embedding_dim = len(vector)

    def set_embeddings(self, vectors: List[List[float]]) -> None:
        if not vectors:
            raise ValueError("At least one embedding vector is required")
        self.set_embedding(vectors[0])
        self.extra_embeddings_json = json.dumps(
            [[float(v) for v in vec] for vec in vectors[1:]]
        )


class ClassSession(Base):
    __tablename__ = "class_sessions"

    id: Mapped[str] = mapped_column(String(128), primary_key=True)
    course_code: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    course_name: Mapped[str] = mapped_column(String(255), nullable=False)
    section: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    room: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    teacher_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True, nullable=False)
    scheduled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="pending_photo", nullable=False)

    kent_source_ref: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    kent_present_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    seen_in_class_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    flagged_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    missed_scan_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    unknown_face_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    photo_path: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    annotated_path: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    image_width: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    image_height: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    photo_uploaded_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    photo_expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    photo_deleted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    match_threshold_used: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    scan_quality_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    finalized_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    finalized_by_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    webhook_status: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    teacher: Mapped["User"] = relationship(
        "User",
        back_populates="sessions",
        foreign_keys=[teacher_id],
    )
    student_records: Mapped[List["SessionStudentRecord"]] = relationship(
        "SessionStudentRecord",
        back_populates="session",
        cascade="all, delete-orphan",
    )
    unknown_faces: Mapped[List["UnknownFaceDetection"]] = relationship(
        "UnknownFaceDetection",
        back_populates="session",
        cascade="all, delete-orphan",
    )


class SessionStudentRecord(Base):
    __tablename__ = "session_student_records"
    __table_args__ = (UniqueConstraint("session_id", "roll_no", name="uq_session_roll"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(
        ForeignKey("class_sessions.id", ondelete="CASCADE"), index=True, nullable=False
    )
    roll_no: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    student_name: Mapped[str] = mapped_column(String(255), nullable=False)
    kent_status: Mapped[str] = mapped_column(String(32), nullable=False)
    seen_in_photo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    confidence: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    bbox_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    category: Mapped[str] = mapped_column(String(32), nullable=False)
    decision: Mapped[str] = mapped_column(String(32), default="pending", nullable=False)
    decision_note: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    decided_by_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    decided_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    session: Mapped["ClassSession"] = relationship("ClassSession", back_populates="student_records")


class UnknownFaceDetection(Base):
    __tablename__ = "unknown_face_detections"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(
        ForeignKey("class_sessions.id", ondelete="CASCADE"), index=True, nullable=False
    )
    face_index: Mapped[int] = mapped_column(Integer, nullable=False)
    bbox_json: Mapped[str] = mapped_column(Text, nullable=False)
    det_score: Mapped[float] = mapped_column(Float, nullable=False)
    best_similarity: Mapped[float] = mapped_column(Float, nullable=False)

    session: Mapped["ClassSession"] = relationship("ClassSession", back_populates="unknown_faces")


class ClassroomCamera(Base):
    """Registered classroom CCTV / IP / kiosk camera feeds."""

    __tablename__ = "classroom_cameras"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    room: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    camera_type: Mapped[str] = mapped_column(String(32), default="rtsp_cctv", nullable=False)
    stream_url: Mapped[str] = mapped_column(String(512), nullable=False)
    username: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    last_status: Mapped[str] = mapped_column(String(32), default="idle", nullable=False)
    last_captured_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True, nullable=False)
    actor_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    actor_email: Mapped[str] = mapped_column(String(255), nullable=False)
    actor_role: Mapped[str] = mapped_column(String(32), nullable=False)
    action: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    session_id: Mapped[Optional[str]] = mapped_column(String(128), index=True, nullable=True)
    target_roll_no: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    details_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)


class AppSetting(Base):
    __tablename__ = "app_settings"

    key: Mapped[str] = mapped_column(String(128), primary_key=True)
    value: Mapped[str] = mapped_column(String(512), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )
