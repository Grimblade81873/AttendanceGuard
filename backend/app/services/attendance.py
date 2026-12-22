"""Attendance verification, photo quality analysis, retake merge, and settings."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np
from sqlalchemy.orm import Session

from app.adapters.kent import KentAdapter, KentAdapterError, build_kent_adapter
from app.core.config import Settings, get_settings
from app.engine.annotator import annotate_image
from app.engine.face_engine import FaceEngine, get_face_engine
from app.engine.matcher import (
    EnrolledStudent,
    KentStudentRecord,
    compare_with_kent,
    match_faces,
    parse_kent_csv,
)
from app.engine.quality import analyze_scan_quality
from app.models.entities import (
    AppSetting,
    ClassSession,
    SessionStudentRecord,
    StudentEmbedding,
    UnknownFaceDetection,
    User,
)
from app.services.audit import record_audit_log


def get_effective_threshold(db: Session, settings: Optional[Settings] = None) -> float:
    cfg = settings or get_settings()
    row = db.query(AppSetting).filter(AppSetting.key == "face_match_threshold").first()
    if row is not None:
        try:
            return float(row.value)
        except ValueError:
            pass
    return cfg.face_match_threshold


def get_effective_retention_hours(db: Session, settings: Optional[Settings] = None) -> int:
    cfg = settings or get_settings()
    row = db.query(AppSetting).filter(AppSetting.key == "photo_retention_hours").first()
    if row is not None:
        try:
            return int(row.value)
        except ValueError:
            pass
    return cfg.photo_retention_hours


def get_effective_tiled_detection(db: Session, settings: Optional[Settings] = None) -> bool:
    cfg = settings or get_settings()
    row = db.query(AppSetting).filter(AppSetting.key == "face_tiled_detection").first()
    if row is not None:
        return row.value.strip().lower() in {"1", "true", "yes"}
    return cfg.face_tiled_detection


def set_app_setting(db: Session, key: str, value: str) -> None:
    row = db.query(AppSetting).filter(AppSetting.key == key).first()
    if row is None:
        row = AppSetting(key=key, value=value)
        db.add(row)
    else:
        row.value = value


def _load_enrolled_students(db: Session) -> List[EnrolledStudent]:
    rows = db.query(StudentEmbedding).order_by(StudentEmbedding.roll_no).all()
    students: List[EnrolledStudent] = []
    for r in rows:
        all_vecs = r.get_all_embeddings()
        primary = np.asarray(all_vecs[0], dtype=np.float32)
        extras = tuple(np.asarray(v, dtype=np.float32) for v in all_vecs[1:])
        students.append(
            EnrolledStudent(
                roll_no=r.roll_no,
                name=r.name,
                embedding=primary,
                extra_embeddings=extras,
            )
        )
    return students


def _remove_file_if_exists(raw_path: Optional[str]) -> None:
    if not raw_path:
        return
    path = Path(raw_path)
    if path.exists() and path.is_file():
        path.unlink(missing_ok=True)


def process_session_photo_upload(
    *,
    db: Session,
    session: ClassSession,
    actor: User,
    image_bytes: bytes,
    original_filename: str,
    kent_csv_bytes: Optional[bytes] = None,
    merge: bool = False,
    source_label: str = "upload",
    face_engine: Optional[FaceEngine] = None,
    kent_adapter: Optional[KentAdapter] = None,
    settings: Optional[Settings] = None,
) -> bool:
    """Save temporary photo, run enhanced InsightFace detection/matching & quality diagnostics.

    When ``merge=True``, preserves previously spotted/reviewed student records from
    the earlier wide photo and upgrades any newly captured faces from the retake zone.
    Returns ``True`` if zero faces were found in the uploaded photo.
    """
    cfg = settings or get_settings()
    cfg.ensure_runtime_dirs()

    ext = Path(original_filename or "photo.jpg").suffix.lower()
    if ext not in {".jpg", ".jpeg", ".png", ".webp"}:
        ext = ".jpg"

    now = datetime.now(timezone.utc)
    stamp = now.strftime("%Y%m%d%H%M%S")
    upload_path = Path(cfg.upload_dir) / f"{session.id}_{stamp}{ext}"
    annotated_path = Path(cfg.annotated_dir) / f"{session.id}_{stamp}_annotated.jpg"

    _remove_file_if_exists(session.photo_path)
    _remove_file_if_exists(session.annotated_path)
    upload_path.write_bytes(image_bytes)

    # Resolve Kent records: explicit CSV upload > KentAdapter > existing session Kent state.
    kent_records: List[KentStudentRecord] = []
    if kent_csv_bytes:
        tmp_csv = Path(cfg.upload_dir) / f"{session.id}_{stamp}_kent.csv"
        tmp_csv.write_bytes(kent_csv_bytes)
        try:
            kent_records = parse_kent_csv(tmp_csv)
        finally:
            tmp_csv.unlink(missing_ok=True)
    else:
        existing_rows = (
            db.query(SessionStudentRecord)
            .filter(SessionStudentRecord.session_id == session.id)
            .all()
        )
        if existing_rows:
            kent_records = [
                KentStudentRecord(
                    roll_no=r.roll_no,
                    status="present" if r.kent_status == "present" else "absent",
                    name=r.student_name,
                    is_present=(r.kent_status == "present"),
                )
                for r in existing_rows
                if r.kent_status in {"present", "absent"}
            ]
        else:
            adapter = kent_adapter or build_kent_adapter(cfg)
            try:
                kent_records = adapter.get_present_students(session.id)
            except KentAdapterError:
                kent_records = []

    engine = face_engine or get_face_engine()
    threshold = get_effective_threshold(db, cfg)
    retention_hours = get_effective_retention_hours(db, cfg)
    tiled = get_effective_tiled_detection(db, cfg)
    enrolled = _load_enrolled_students(db)
    enrolled_by_roll = {s.roll_no: s.name for s in enrolled}

    try:
        detected_faces, width, height = engine.detect_faces(
            upload_path,
            det_size=(cfg.face_det_width, cfg.face_det_height),
            tiled=tiled,
        )
    except TypeError:
        # Backwards-compatible call for stub engines in tests that don't accept tiled=
        detected_faces, width, height = engine.detect_faces(
            upload_path,
            det_size=(cfg.face_det_width, cfg.face_det_height),
        )

    face_matches = match_faces(detected_faces, enrolled, threshold=threshold)
    comparison = compare_with_kent(face_matches, kent_records, enrolled_students=enrolled)
    quality = analyze_scan_quality(
        face_matches,
        image_width=width,
        image_height=height,
        kent_present_count=comparison.kent_present_count,
        verified_count=len(comparison.verified),
        settings=cfg,
    )

    status_by_roll: Dict[str, str] = {}
    for fm in comparison.verified:
        if fm.roll_no:
            status_by_roll[fm.roll_no] = "verified"
    for fm in comparison.missed_scan:
        if fm.roll_no:
            status_by_roll[fm.roll_no] = "missed_scan"

    annotate_image(
        image_path=upload_path,
        output_path=annotated_path,
        face_matches=face_matches,
        status_by_roll=status_by_roll,
    )

    prior_records_by_roll: Dict[str, SessionStudentRecord] = {}
    if merge:
        for old in (
            db.query(SessionStudentRecord)
            .filter(SessionStudentRecord.session_id == session.id)
            .all()
        ):
            prior_records_by_roll[old.roll_no] = old

    if not merge:
        db.query(SessionStudentRecord).filter(
            SessionStudentRecord.session_id == session.id
        ).delete()
    db.query(UnknownFaceDetection).filter(
        UnknownFaceDetection.session_id == session.id
    ).delete()

    if merge and prior_records_by_roll:
        matched_in_retake = {
            fm.roll_no: fm for fm in [*comparison.verified, *comparison.missed_scan] if fm.roll_no
        }
        for roll_no, fm in matched_in_retake.items():
            existing = prior_records_by_roll.get(roll_no)
            if existing is None:
                db.add(
                    SessionStudentRecord(
                        session_id=session.id,
                        roll_no=roll_no,
                        student_name=fm.name,
                        kent_status="not_listed",
                        seen_in_photo=True,
                        confidence=fm.similarity,
                        bbox_json=json.dumps(list(fm.bbox)),
                        category="missed_scan",
                        decision="pending",
                    )
                )
            else:
                existing.seen_in_photo = True
                existing.confidence = max(existing.confidence or 0.0, fm.similarity)
                existing.bbox_json = json.dumps(list(fm.bbox))
                if existing.kent_status == "present":
                    existing.category = "verified"
                    if existing.decision == "pending":
                        existing.decision = "auto_verified"
        db.flush()
        # Re-read updated records after merge to recalculate counts accurately
        merged_rows = (
            db.query(SessionStudentRecord)
            .filter(SessionStudentRecord.session_id == session.id)
            .all()
        )
        session.kent_present_count = sum(1 for r in merged_rows if r.kent_status == "present")
        session.seen_in_class_count = sum(1 for r in merged_rows if r.seen_in_photo) + len(
            comparison.unknown_faces
        )
        session.flagged_count = sum(1 for r in merged_rows if r.category == "suspected_proxy")
        session.missed_scan_count = sum(1 for r in merged_rows if r.category == "missed_scan")
    else:
        for fm in comparison.verified:
            db.add(
                SessionStudentRecord(
                    session_id=session.id,
                    roll_no=fm.roll_no or "",
                    student_name=fm.name,
                    kent_status="present",
                    seen_in_photo=True,
                    confidence=fm.similarity,
                    bbox_json=json.dumps(list(fm.bbox)),
                    category="verified",
                    decision="auto_verified",
                )
            )

        for rec in comparison.suspected_proxy:
            db.add(
                SessionStudentRecord(
                    session_id=session.id,
                    roll_no=rec.roll_no,
                    student_name=rec.name or enrolled_by_roll.get(rec.roll_no, rec.roll_no),
                    kent_status="present",
                    seen_in_photo=False,
                    confidence=0.0,
                    bbox_json=None,
                    category="suspected_proxy",
                    decision="pending",
                )
            )

        for fm in comparison.missed_scan:
            db.add(
                SessionStudentRecord(
                    session_id=session.id,
                    roll_no=fm.roll_no or "",
                    student_name=fm.name,
                    kent_status="not_listed",
                    seen_in_photo=True,
                    confidence=fm.similarity,
                    bbox_json=json.dumps(list(fm.bbox)),
                    category="missed_scan",
                    decision="pending",
                )
            )

        session.kent_present_count = comparison.kent_present_count
        session.seen_in_class_count = comparison.seen_in_class_count
        session.flagged_count = len(comparison.suspected_proxy)
        session.missed_scan_count = len(comparison.missed_scan)

    for uf in comparison.unknown_faces:
        db.add(
            UnknownFaceDetection(
                session_id=session.id,
                face_index=uf.face_index,
                bbox_json=json.dumps(list(uf.bbox)),
                det_score=uf.det_score,
                best_similarity=uf.similarity,
            )
        )

    session.photo_path = str(upload_path)
    session.annotated_path = str(annotated_path)
    session.image_width = width
    session.image_height = height
    session.photo_uploaded_at = now
    session.photo_expires_at = now + timedelta(hours=retention_hours)
    session.photo_deleted_at = None
    session.match_threshold_used = threshold
    session.scan_quality_json = json.dumps(quality.to_dict())
    session.unknown_face_count = len(comparison.unknown_faces)
    session.status = "in_review"
    session.finalized_at = None
    session.finalized_by_id = None

    record_audit_log(
        db,
        actor_id=actor.id,
        actor_email=actor.email,
        actor_role=actor.role,
        action="upload_retake_photo" if merge else f"upload_{source_label}",
        session_id=session.id,
        details={
            "faces_detected": len(detected_faces),
            "readable_faces": quality.readable_faces,
            "low_clarity_faces": quality.low_clarity_faces,
            "kent_present_count": session.kent_present_count,
            "flagged_count": session.flagged_count,
            "merge": merge,
            "source": source_label,
        },
    )
    db.commit()
    return len(detected_faces) == 0
