"""Retention cleanup for temporary classroom photos and annotated outputs."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Dict

from sqlalchemy.orm import Session

from app.models.entities import ClassSession


def purge_expired_photos(db: Session, now: datetime | None = None) -> Dict[str, int]:
    """Delete classroom photos whose retention deadline has elapsed.

    Student attendance records and decision history remain intact; only the raw
    and annotated class photo files are purged from disk.
    """
    current_time = now or datetime.now(timezone.utc)
    expired_sessions = (
        db.query(ClassSession)
        .filter(
            ClassSession.photo_deleted_at.is_(None),
            ClassSession.photo_expires_at.is_not(None),
            ClassSession.photo_expires_at <= current_time,
        )
        .all()
    )

    files_deleted = 0
    sessions_cleaned = 0

    for session in expired_sessions:
        removed_any = False
        for attr in ("photo_path", "annotated_path"):
            raw_path = getattr(session, attr)
            if not raw_path:
                continue
            file_path = Path(raw_path)
            if file_path.exists() and file_path.is_file():
                file_path.unlink(missing_ok=True)
                files_deleted += 1
                removed_any = True
            setattr(session, attr, None)

        session.photo_deleted_at = current_time
        if removed_any or session.photo_uploaded_at is not None:
            sessions_cleaned += 1

    if sessions_cleaned > 0:
        db.commit()

    return {"sessions_cleaned": sessions_cleaned, "files_deleted": files_deleted}
