"""Versioned REST API endpoints under /api/v1."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
from typing import Any, Dict, List, Optional
import uuid

from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.adapters.auth import AuthError, build_auth_provider
from app.adapters.camera import CameraAdapterError, build_camera_adapter
from app.adapters.kent import KentAdapterError, build_kent_adapter
from app.api.v1.deps import (
    get_authorized_session,
    get_current_identity,
    get_current_user,
    require_roles,
)
from app.core.config import get_settings
from app.core.database import get_db
from app.engine.face_engine import FaceEngineError
from app.engine.retention import purge_expired_photos
from app.models.entities import (
    AuditLog,
    ClassSession,
    ClassroomCamera,
    SessionStudentRecord,
    StudentEmbedding,
    UnknownFaceDetection,
    User,
)
from app.schemas.api import (
    AuditLogOut,
    CameraOut,
    CameraTestOut,
    CreateCameraRequest,
    CreateSessionRequest,
    DecisionRequest,
    FinalizeRequest,
    HistorySummaryOut,
    LoginRequest,
    LoginResponse,
    PortalConfigOut,
    PortalPushOut,
    PortalSyncOut,
    PortalTestOut,
    PurgeResultOut,
    ScanQualityOut,
    SessionDetailOut,
    SessionStudentOut,
    SessionSummaryOut,
    SettingsOut,
    StudentEmbeddingSummary,
    ThemeConfigOut,
    TrendPointOut,
    UnknownFaceOut,
    UpdatePortalConfigRequest,
    UpdateSettingsRequest,
    UserSummary,
    WeeklyBucketOut,
)
from app.services.attendance import (
    get_effective_retention_hours,
    get_effective_threshold,
    get_effective_tiled_detection,
    process_session_photo_upload,
    set_app_setting,
)
from app.services.audit import record_audit_log
from app.services.demo_seed import DEMO_ACCOUNTS
from app.services.exporter import (
    build_final_attendance_payload,
    export_history_csv,
    export_history_pdf,
    export_session_csv,
    export_session_json,
)
from app.services.portal_connector import (
    get_portal_config_dict,
    push_session_to_portal,
    sync_from_newton_portal,
    test_portal_connection,
    update_portal_config,
)
from app.services.webhook import dispatch_finalize_webhook


router = APIRouter()


def _serialize_session_summary(session: ClassSession, db: Session) -> SessionSummaryOut:
    pending_flags = (
        db.query(SessionStudentRecord)
        .filter(
            SessionStudentRecord.session_id == session.id,
            SessionStudentRecord.category == "suspected_proxy",
            SessionStudentRecord.decision == "pending",
        )
        .count()
    )
    has_photo = bool(
        session.photo_deleted_at is None
        and session.annotated_path
        and Path(session.annotated_path).exists()
    )
    teacher_name = session.teacher.full_name if session.teacher else "Faculty"
    return SessionSummaryOut(
        id=session.id,
        course_code=session.course_code,
        course_name=session.course_name,
        section=session.section,
        room=session.room,
        teacher_id=session.teacher_id,
        teacher_name=teacher_name,
        scheduled_at=session.scheduled_at,
        status=session.status,
        kent_present_count=session.kent_present_count,
        seen_in_class_count=session.seen_in_class_count,
        flagged_count=session.flagged_count,
        missed_scan_count=session.missed_scan_count,
        unknown_face_count=session.unknown_face_count,
        pending_flags_count=pending_flags,
        has_photo=has_photo,
        photo_deleted_at=session.photo_deleted_at,
        photo_expires_at=session.photo_expires_at,
        finalized_at=session.finalized_at,
        webhook_status=session.webhook_status,
    )


def _serialize_session_detail(
    session: ClassSession,
    db: Session,
    no_faces_found: bool = False,
) -> SessionDetailOut:
    summary = _serialize_session_summary(session, db)
    records = (
        db.query(SessionStudentRecord)
        .filter(SessionStudentRecord.session_id == session.id)
        .order_by(SessionStudentRecord.roll_no)
        .all()
    )
    unknowns = (
        db.query(UnknownFaceDetection)
        .filter(UnknownFaceDetection.session_id == session.id)
        .order_by(UnknownFaceDetection.face_index)
        .all()
    )
    prefix = get_settings().api_prefix
    scan_quality = None
    if session.scan_quality_json:
        try:
            scan_quality = ScanQualityOut(**json.loads(session.scan_quality_json))
        except Exception:
            scan_quality = None

    return SessionDetailOut(
        **summary.model_dump(),
        image_width=session.image_width,
        image_height=session.image_height,
        match_threshold_used=session.match_threshold_used,
        photo_url=f"{prefix}/sessions/{session.id}/photo" if summary.has_photo else None,
        annotated_url=f"{prefix}/sessions/{session.id}/annotated" if summary.has_photo else None,
        no_faces_found=no_faces_found
        or (session.photo_uploaded_at is not None and session.seen_in_class_count == 0),
        scan_quality=scan_quality,
        student_records=[
            SessionStudentOut(
                roll_no=r.roll_no,
                student_name=r.student_name,
                kent_status=r.kent_status,
                seen_in_photo=r.seen_in_photo,
                confidence=r.confidence,
                bbox=json.loads(r.bbox_json) if r.bbox_json else None,
                category=r.category,
                decision=r.decision,
                decision_note=r.decision_note,
                decided_at=r.decided_at,
            )
            for r in records
        ],
        unknown_faces=[
            UnknownFaceOut(
                face_index=u.face_index,
                bbox=json.loads(u.bbox_json),
                det_score=u.det_score,
                best_similarity=u.best_similarity,
            )
            for u in unknowns
        ],
    )


@router.get("/theme", response_model=ThemeConfigOut, tags=["portal"])
def get_portal_theme() -> ThemeConfigOut:
    cfg = get_settings()
    return ThemeConfigOut(
        app_name=cfg.app_name,
        brand_name=cfg.portal_brand_name,
        primary_color=cfg.portal_primary_color,
        accent_color=cfg.portal_accent_color,
        logo_url=cfg.portal_logo_url,
        demo_mode=cfg.demo_mode,
        auth_provider=cfg.auth_provider,
    )


@router.get("/auth/demo-accounts", tags=["auth"])
def list_demo_accounts() -> Dict[str, Any]:
    cfg = get_settings()
    if not cfg.demo_mode:
        return {"demo_mode": False, "accounts": []}
    return {
        "demo_mode": True,
        "accounts": [
            {
                "email": a["email"],
                "full_name": a["full_name"],
                "role": a["role"],
                "password": a["password"],
            }
            for a in DEMO_ACCOUNTS
        ],
    }


@router.post("/auth/login", response_model=LoginResponse, tags=["auth"])
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> LoginResponse:
    provider = build_auth_provider()
    try:
        token, identity = provider.login_with_credentials(db, payload.email, payload.password)
    except AuthError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc)) from exc

    record_audit_log(
        db,
        actor_id=identity.user_id,
        actor_email=identity.email,
        actor_role=identity.role,
        action="login",
        details={"provider": identity.provider},
    )
    db.commit()

    return LoginResponse(
        access_token=token,
        user=UserSummary(
            id=identity.user_id,
            email=identity.email,
            full_name=identity.full_name,
            role=identity.role,
            provider=identity.provider,
        ),
    )


@router.get("/auth/me", response_model=UserSummary, tags=["auth"])
def auth_me(identity=Depends(get_current_identity)) -> UserSummary:
    return UserSummary(
        id=identity.user_id,
        email=identity.email,
        full_name=identity.full_name,
        role=identity.role,
        provider=identity.provider,
    )


@router.get("/sessions", response_model=List[SessionSummaryOut], tags=["sessions"])
def list_sessions(
    course_code: Optional[str] = Query(default=None),
    session_status: Optional[str] = Query(default=None, alias="status"),
    search: Optional[str] = Query(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[SessionSummaryOut]:
    purge_expired_photos(db)
    query = db.query(ClassSession)
    if user.role == "teacher":
        query = query.filter(ClassSession.teacher_id == user.id)
    if course_code:
        query = query.filter(ClassSession.course_code == course_code)
    if session_status:
        query = query.filter(ClassSession.status == session_status)

    sessions = query.order_by(ClassSession.scheduled_at.desc()).all()
    if search:
        needle = search.strip().lower()
        sessions = [
            s
            for s in sessions
            if needle in s.id.lower()
            or needle in s.course_code.lower()
            or needle in s.course_name.lower()
            or (s.section and needle in s.section.lower())
        ]
    return [_serialize_session_summary(s, db) for s in sessions]


@router.post("/sessions", response_model=SessionDetailOut, status_code=201, tags=["sessions"])
def create_session(
    payload: CreateSessionRequest,
    user: User = Depends(require_roles("teacher", "admin")),
    db: Session = Depends(get_db),
) -> SessionDetailOut:
    session_id = payload.id or f"{payload.course_code.upper()}-{uuid.uuid4().hex[:8].upper()}"
    if db.query(ClassSession).filter(ClassSession.id == session_id).first():
        raise HTTPException(status_code=409, detail=f"Session '{session_id}' already exists.")

    scheduled_at = payload.scheduled_at or datetime.now(timezone.utc)
    session = ClassSession(
        id=session_id,
        course_code=payload.course_code,
        course_name=payload.course_name,
        section=payload.section,
        room=payload.room,
        teacher_id=user.id,
        scheduled_at=scheduled_at,
        status="pending_photo",
    )
    db.add(session)
    db.flush()

    if payload.sync_from_kent:
        adapter = build_kent_adapter()
        try:
            kent_records = adapter.get_present_students(session_id)
            for rec in kent_records:
                if rec.is_present:
                    db.add(
                        SessionStudentRecord(
                            session_id=session.id,
                            roll_no=rec.roll_no,
                            student_name=rec.name or rec.roll_no,
                            kent_status="present",
                            seen_in_photo=False,
                            category="suspected_proxy",
                            decision="pending",
                        )
                    )
            session.kent_present_count = len([r for r in kent_records if r.is_present])
        except KentAdapterError:
            pass

    db.commit()
    db.refresh(session)
    return _serialize_session_detail(session, db)


@router.get("/sessions/{session_id}", response_model=SessionDetailOut, tags=["sessions"])
def get_session(
    session_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SessionDetailOut:
    purge_expired_photos(db)
    session = get_authorized_session(session_id, user, db, require_write=False)
    return _serialize_session_detail(session, db)


@router.post("/sessions/{session_id}/upload", response_model=SessionDetailOut, tags=["sessions"])
async def upload_class_photo(
    session_id: str,
    photo: UploadFile = File(...),
    kent_csv: Optional[UploadFile] = File(default=None),
    merge: bool = Query(default=False),
    user: User = Depends(require_roles("teacher", "admin")),
    db: Session = Depends(get_db),
) -> SessionDetailOut:
    session = get_authorized_session(session_id, user, db, require_write=True)
    cfg = get_settings()
    image_bytes = await photo.read()
    max_bytes = cfg.max_upload_mb * 1024 * 1024
    if not image_bytes:
        raise HTTPException(status_code=400, detail="Uploaded photo is empty.")
    if len(image_bytes) > max_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"Uploaded photo exceeds {cfg.max_upload_mb} MB limit.",
        )

    kent_csv_bytes = await kent_csv.read() if kent_csv else None

    try:
        no_faces_found = process_session_photo_upload(
            db=db,
            session=session,
            actor=user,
            image_bytes=image_bytes,
            original_filename=photo.filename or "class_photo.jpg",
            kent_csv_bytes=kent_csv_bytes,
            merge=merge,
            source_label="photo",
        )
    except (FaceEngineError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    db.refresh(session)
    return _serialize_session_detail(session, db, no_faces_found=no_faces_found)


@router.get("/sessions/{session_id}/photo", tags=["sessions"])
def get_session_photo(
    session_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    purge_expired_photos(db)
    session = get_authorized_session(session_id, user, db, require_write=False)
    if session.photo_deleted_at or not session.photo_path or not Path(session.photo_path).exists():
        raise HTTPException(
            status_code=404,
            detail="Class photo is not available or was removed per retention policy.",
        )
    return FileResponse(session.photo_path)


@router.get("/sessions/{session_id}/annotated", tags=["sessions"])
def get_session_annotated_photo(
    session_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    purge_expired_photos(db)
    session = get_authorized_session(session_id, user, db, require_write=False)
    if (
        session.photo_deleted_at
        or not session.annotated_path
        or not Path(session.annotated_path).exists()
    ):
        raise HTTPException(
            status_code=404,
            detail="Annotated class photo is not available or was removed per retention policy.",
        )
    return FileResponse(session.annotated_path)


@router.post(
    "/sessions/{session_id}/records/{roll_no}/decision",
    response_model=SessionDetailOut,
    tags=["sessions"],
)
def set_student_decision(
    session_id: str,
    roll_no: str,
    payload: DecisionRequest,
    user: User = Depends(require_roles("teacher", "admin")),
    db: Session = Depends(get_db),
) -> SessionDetailOut:
    session = get_authorized_session(session_id, user, db, require_write=True)
    record = (
        db.query(SessionStudentRecord)
        .filter(
            SessionStudentRecord.session_id == session.id,
            SessionStudentRecord.roll_no == roll_no,
        )
        .first()
    )
    if not record:
        raise HTTPException(status_code=404, detail=f"Student '{roll_no}' not found in session.")

    prev_decision = record.decision
    record.decision = payload.decision
    record.decision_note = payload.note
    record.decided_by_id = user.id
    record.decided_at = datetime.now(timezone.utc)

    action_name = {
        "approved": "approve_flag",
        "rejected": "reject_flag",
        "pending": "undo_decision",
    }[payload.decision]
    record_audit_log(
        db,
        actor_id=user.id,
        actor_email=user.email,
        actor_role=user.role,
        action=action_name,
        session_id=session.id,
        target_roll_no=roll_no,
        details={"previous": prev_decision, "new": payload.decision, "note": payload.note},
    )
    db.commit()
    db.refresh(session)
    return _serialize_session_detail(session, db)


@router.post("/sessions/{session_id}/finalize", response_model=SessionDetailOut, tags=["sessions"])
def finalize_session(
    session_id: str,
    payload: FinalizeRequest = FinalizeRequest(),
    user: User = Depends(require_roles("teacher", "admin")),
    db: Session = Depends(get_db),
) -> SessionDetailOut:
    session = get_authorized_session(session_id, user, db, require_write=True)
    records = (
        db.query(SessionStudentRecord)
        .filter(SessionStudentRecord.session_id == session.id)
        .all()
    )
    pending_count = sum(
        1 for r in records if r.category == "suspected_proxy" and r.decision == "pending"
    )
    if pending_count > 0 and not payload.acknowledge_pending:
        raise HTTPException(
            status_code=409,
            detail=f"{pending_count} flagged student(s) still await a teacher decision.",
        )

    now = datetime.now(timezone.utc)
    session.status = "finalized"
    session.finalized_at = now
    session.finalized_by_id = user.id

    webhook_payload = build_final_attendance_payload(session, records)
    webhook_result = dispatch_finalize_webhook(webhook_payload)
    session.webhook_status = webhook_result.status_label

    record_audit_log(
        db,
        actor_id=user.id,
        actor_email=user.email,
        actor_role=user.role,
        action="finalize_session",
        session_id=session.id,
        details={
            "pending_flags_kept_for_review": pending_count,
            "webhook_status": webhook_result.status_label,
        },
    )
    db.commit()
    db.refresh(session)
    return _serialize_session_detail(session, db)


@router.post("/sessions/{session_id}/push-portal", response_model=PortalPushOut, tags=["portal"])
def push_finalized_to_portal(
    session_id: str,
    user: User = Depends(require_roles("teacher", "admin")),
    db: Session = Depends(get_db),
) -> PortalPushOut:
    session = get_authorized_session(session_id, user, db, require_write=True)
    result = push_session_to_portal(db=db, session=session, actor=user)
    return PortalPushOut(
        ok=result["ok"],
        session_id=result["session_id"],
        webhook_status=result["webhook_status"],
        detail=result["detail"],
    )


@router.get("/sessions/{session_id}/export", tags=["export"])
def export_session(
    session_id: str,
    format: str = Query(default="csv", pattern="^(csv|json)$"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    session = get_authorized_session(session_id, user, db, require_write=False)
    records = (
        db.query(SessionStudentRecord)
        .filter(SessionStudentRecord.session_id == session.id)
        .order_by(SessionStudentRecord.roll_no)
        .all()
    )
    if format == "json":
        content = export_session_json(session, records)
        return Response(
            content=content,
            media_type="application/json",
            headers={
                "Content-Disposition": f'attachment; filename="{session.id}_attendance.json"'
            },
        )
    content = export_session_csv(session, records)
    return Response(
        content=content,
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{session.id}_attendance.csv"'},
    )


@router.get("/history/summary", response_model=HistorySummaryOut, tags=["history"])
def history_summary(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> HistorySummaryOut:
    purge_expired_photos(db)
    query = db.query(ClassSession)
    if user.role == "teacher":
        query = query.filter(ClassSession.teacher_id == user.id)
    sessions = query.order_by(ClassSession.scheduled_at.desc()).all()

    now = datetime.now(timezone.utc)
    today_date = now.date()
    today_sessions = [
        _serialize_session_summary(s, db)
        for s in sessions
        if s.scheduled_at.date() == today_date
    ]

    day_buckets: Dict[str, Dict[str, int]] = defaultdict(
        lambda: {"verified": 0, "flagged": 0, "missed_scan": 0}
    )
    for s in sessions:
        dkey = s.scheduled_at.date().isoformat()
        day_buckets[dkey]["verified"] += max(0, s.seen_in_class_count - s.missed_scan_count)
        day_buckets[dkey]["flagged"] += s.flagged_count
        day_buckets[dkey]["missed_scan"] += s.missed_scan_count

    weekly_series: List[WeeklyBucketOut] = []
    for offset in range(6, -1, -1):
        d = (now - timedelta(days=offset)).date()
        dkey = d.isoformat()
        stats = day_buckets[dkey]
        weekly_series.append(
            WeeklyBucketOut(
                day=d.strftime("%a"),
                date=dkey,
                verified=stats["verified"],
                flagged=stats["flagged"],
                missed_scan=stats["missed_scan"],
            )
        )

    trend_series: List[TrendPointOut] = []
    for s in reversed(sessions[:10]):
        kent = max(s.kent_present_count, 1)
        verified_cnt = max(0, s.kent_present_count - s.flagged_count)
        attendance_rate = round((verified_cnt / kent) * 100, 1) if s.kent_present_count else 0.0
        flag_rate = round((s.flagged_count / kent) * 100, 1) if s.kent_present_count else 0.0
        trend_series.append(
            TrendPointOut(
                label=s.scheduled_at.strftime("%b %d"),
                session_id=s.id,
                course_code=s.course_code,
                attendance_rate=attendance_rate,
                flag_rate=flag_rate,
                kent_present=s.kent_present_count,
                seen_in_class=s.seen_in_class_count,
                flagged=s.flagged_count,
            )
        )

    totals = {
        "total_sessions": len(sessions),
        "finalized_sessions": sum(1 for s in sessions if s.status == "finalized"),
        "pending_review_sessions": sum(1 for s in sessions if s.status != "finalized"),
        "total_flagged": sum(s.flagged_count for s in sessions),
    }

    return HistorySummaryOut(
        today_sessions=today_sessions,
        weekly_series=weekly_series,
        trend_series=trend_series,
        totals=totals,
    )


@router.get("/history/export", tags=["export"])
def export_history(
    format: str = Query(default="csv", pattern="^(csv|pdf)$"),
    course_code: Optional[str] = Query(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = db.query(ClassSession)
    if user.role == "teacher":
        query = query.filter(ClassSession.teacher_id == user.id)
    if course_code:
        query = query.filter(ClassSession.course_code == course_code)
    sessions = query.order_by(ClassSession.scheduled_at.desc()).all()

    if format == "pdf":
        pdf_bytes = export_history_pdf(sessions, get_settings().portal_brand_name)
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={"Content-Disposition": 'attachment; filename="attendanceguard_report.pdf"'},
        )
    csv_text = export_history_csv(sessions)
    return Response(
        content=csv_text,
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="attendanceguard_history.csv"'},
    )


@router.get("/audit", response_model=List[AuditLogOut], tags=["audit"])
def list_audit_logs(
    session_id: Optional[str] = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[AuditLogOut]:
    query = db.query(AuditLog)
    if session_id:
        query = query.filter(AuditLog.session_id == session_id)
    if user.role == "teacher":
        owned_ids = [
            row[0]
            for row in db.query(ClassSession.id)
            .filter(ClassSession.teacher_id == user.id)
            .all()
        ]
        query = query.filter(
            (AuditLog.actor_id == user.id) | (AuditLog.session_id.in_(owned_ids))
        )

    rows = query.order_by(AuditLog.timestamp.desc(), AuditLog.id.desc()).limit(limit).all()
    return [
        AuditLogOut(
            id=r.id,
            timestamp=r.timestamp,
            actor_email=r.actor_email,
            actor_role=r.actor_role,
            action=r.action,
            session_id=r.session_id,
            target_roll_no=r.target_roll_no,
            details=json.loads(r.details_json or "{}"),
        )
        for r in rows
    ]


@router.get("/students", response_model=List[StudentEmbeddingSummary], tags=["students"])
def list_enrolled_students(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[StudentEmbeddingSummary]:
    rows = db.query(StudentEmbedding).order_by(StudentEmbedding.roll_no).all()
    return [
        StudentEmbeddingSummary(
            roll_no=r.roll_no,
            name=r.name,
            embedding_dim=r.embedding_dim,
            template_count=len(r.get_all_embeddings()),
            model_name=r.model_name,
            enrolled_at=r.enrolled_at,
        )
        for r in rows
    ]


@router.delete("/students/{roll_no}", tags=["students"])
def delete_student_data(
    roll_no: str,
    admin: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    student = db.query(StudentEmbedding).filter(StudentEmbedding.roll_no == roll_no).first()
    if not student:
        raise HTTPException(status_code=404, detail=f"Student '{roll_no}' not found.")

    student_name = student.name
    db.delete(student)
    record_audit_log(
        db,
        actor_id=admin.id,
        actor_email=admin.email,
        actor_role=admin.role,
        action="delete_student_data",
        target_roll_no=roll_no,
        details={"deleted_name": student_name, "embeddings_removed": True},
    )
    db.commit()
    return {"deleted": True, "roll_no": roll_no}


# --- Classroom CCTV & Facial Camera System Endpoints ---

@router.get("/cameras", response_model=List[CameraOut], tags=["cameras"])
def list_cameras(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[CameraOut]:
    rows = db.query(ClassroomCamera).order_by(ClassroomCamera.room, ClassroomCamera.name).all()
    return [
        CameraOut(
            id=c.id,
            name=c.name,
            room=c.room,
            camera_type=c.camera_type,
            stream_url=c.stream_url,
            username=c.username,
            is_active=c.is_active,
            last_status=c.last_status,
            last_captured_at=c.last_captured_at,
        )
        for c in rows
    ]


@router.post("/cameras", response_model=CameraOut, status_code=201, tags=["cameras"])
def create_camera(
    payload: CreateCameraRequest,
    user: User = Depends(require_roles("teacher", "admin")),
    db: Session = Depends(get_db),
) -> CameraOut:
    cam = ClassroomCamera(
        name=payload.name.strip(),
        room=payload.room.strip(),
        camera_type=payload.camera_type,
        stream_url=payload.stream_url.strip(),
        username=payload.username,
        is_active=True,
        last_status="idle",
    )
    db.add(cam)
    db.flush()
    record_audit_log(
        db,
        actor_id=user.id,
        actor_email=user.email,
        actor_role=user.role,
        action="register_camera",
        details={"camera_id": cam.id, "room": cam.room, "type": cam.camera_type},
    )
    db.commit()
    db.refresh(cam)
    return CameraOut(
        id=cam.id,
        name=cam.name,
        room=cam.room,
        camera_type=cam.camera_type,
        stream_url=cam.stream_url,
        username=cam.username,
        is_active=cam.is_active,
        last_status=cam.last_status,
        last_captured_at=cam.last_captured_at,
    )


@router.delete("/cameras/{camera_id}", tags=["cameras"])
def delete_camera(
    camera_id: int,
    user: User = Depends(require_roles("teacher", "admin")),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    cam = db.query(ClassroomCamera).filter(ClassroomCamera.id == camera_id).first()
    if not cam:
        raise HTTPException(status_code=404, detail="Camera not found.")
    db.delete(cam)
    db.commit()
    return {"deleted": True, "camera_id": camera_id}


@router.post("/cameras/{camera_id}/test", response_model=CameraTestOut, tags=["cameras"])
def test_camera(
    camera_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CameraTestOut:
    cam = db.query(ClassroomCamera).filter(ClassroomCamera.id == camera_id).first()
    if not cam:
        raise HTTPException(status_code=404, detail="Camera not found.")
    adapter = build_camera_adapter(cam)
    result = adapter.test_connection()
    cam.last_status = result.status
    db.commit()
    return CameraTestOut(
        ok=result.ok,
        status=result.status,
        detail=result.detail,
        resolution=result.resolution,
    )


@router.get("/cameras/{camera_id}/snapshot", tags=["cameras"])
def preview_camera_snapshot(
    camera_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    cam = db.query(ClassroomCamera).filter(ClassroomCamera.id == camera_id).first()
    if not cam:
        raise HTTPException(status_code=404, detail="Camera not found.")
    adapter = build_camera_adapter(cam)
    try:
        frame = adapter.capture_frame()
    except CameraAdapterError as exc:
        cam.last_status = "error"
        db.commit()
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    cam.last_status = "online"
    db.commit()
    return Response(content=frame, media_type="image/jpeg")


@router.post(
    "/cameras/{camera_id}/capture-session/{session_id}",
    response_model=SessionDetailOut,
    tags=["cameras"],
)
def capture_cctv_for_session(
    camera_id: int,
    session_id: str,
    merge: bool = Query(default=False),
    user: User = Depends(require_roles("teacher", "admin")),
    db: Session = Depends(get_db),
) -> SessionDetailOut:
    session = get_authorized_session(session_id, user, db, require_write=True)
    cam = db.query(ClassroomCamera).filter(ClassroomCamera.id == camera_id).first()
    if not cam:
        raise HTTPException(status_code=404, detail="Camera not found.")

    adapter = build_camera_adapter(cam)
    try:
        frame_bytes = adapter.capture_frame()
    except CameraAdapterError as exc:
        cam.last_status = "error"
        db.commit()
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    cam.last_status = "online"
    cam.last_captured_at = datetime.now(timezone.utc)
    no_faces = process_session_photo_upload(
        db=db,
        session=session,
        actor=user,
        image_bytes=frame_bytes,
        original_filename=f"cctv_{cam.room}_{cam.id}.jpg",
        merge=merge,
        source_label="cctv",
    )
    db.refresh(session)
    return _serialize_session_detail(session, db, no_faces_found=no_faces)


# --- Newton Portal Connector Endpoints ---

@router.get("/portal/config", response_model=PortalConfigOut, tags=["portal"])
def portal_config(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PortalConfigOut:
    return PortalConfigOut(**get_portal_config_dict(db))


@router.patch("/portal/config", response_model=PortalConfigOut, tags=["portal"])
def portal_config_update(
    payload: UpdatePortalConfigRequest,
    user: User = Depends(require_roles("teacher", "admin")),
    db: Session = Depends(get_db),
) -> PortalConfigOut:
    updated = update_portal_config(db, payload.model_dump(exclude_none=True), actor=user)
    return PortalConfigOut(**updated)


@router.post("/portal/test", response_model=PortalTestOut, tags=["portal"])
def portal_connection_test(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PortalTestOut:
    res = test_portal_connection(db)
    return PortalTestOut(**res)


@router.post("/portal/sync", response_model=PortalSyncOut, tags=["portal"])
def portal_sync_roster(
    session_id: str = Query(default="CS201-TODAY-0900"),
    user: User = Depends(require_roles("teacher", "admin")),
    db: Session = Depends(get_db),
) -> PortalSyncOut:
    res = sync_from_newton_portal(db=db, actor=user, session_id=session_id)
    return PortalSyncOut(**res)


# --- Settings & Maintenance ---

@router.get("/settings", response_model=SettingsOut, tags=["settings"])
def get_system_settings(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SettingsOut:
    cfg = get_settings()
    return SettingsOut(
        face_match_threshold=get_effective_threshold(db, cfg),
        photo_retention_hours=get_effective_retention_hours(db, cfg),
        face_tiled_detection=get_effective_tiled_detection(db, cfg),
        face_det_width=cfg.face_det_width,
        face_det_height=cfg.face_det_height,
        kent_adapter=cfg.kent_adapter,
        auth_provider=cfg.auth_provider,
        demo_mode=cfg.demo_mode,
    )


@router.patch("/settings", response_model=SettingsOut, tags=["settings"])
def update_system_settings(
    payload: UpdateSettingsRequest,
    user: User = Depends(require_roles("teacher", "admin")),
    db: Session = Depends(get_db),
) -> SettingsOut:
    changes: Dict[str, Any] = {}
    if payload.face_match_threshold is not None:
        set_app_setting(db, "face_match_threshold", str(payload.face_match_threshold))
        changes["face_match_threshold"] = payload.face_match_threshold
    if payload.photo_retention_hours is not None:
        set_app_setting(db, "photo_retention_hours", str(payload.photo_retention_hours))
        changes["photo_retention_hours"] = payload.photo_retention_hours
    if payload.face_tiled_detection is not None:
        set_app_setting(db, "face_tiled_detection", "true" if payload.face_tiled_detection else "false")
        changes["face_tiled_detection"] = payload.face_tiled_detection

    if changes:
        record_audit_log(
            db,
            actor_id=user.id,
            actor_email=user.email,
            actor_role=user.role,
            action="update_settings",
            details=changes,
        )
        db.commit()

    return get_system_settings(user=user, db=db)


@router.post("/maintenance/purge-photos", response_model=PurgeResultOut, tags=["maintenance"])
def trigger_photo_purge(
    admin: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> PurgeResultOut:
    result = purge_expired_photos(db)
    record_audit_log(
        db,
        actor_id=admin.id,
        actor_email=admin.email,
        actor_role=admin.role,
        action="purge_expired_photos",
        details=result,
    )
    db.commit()
    return PurgeResultOut(**result)
