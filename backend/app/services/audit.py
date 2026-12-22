"""Audit log recording helper."""

from __future__ import annotations

import json
from typing import Any, Dict, Optional

from sqlalchemy.orm import Session

from app.models.entities import AuditLog


def record_audit_log(
    db: Session,
    *,
    actor_id: Optional[int],
    actor_email: str,
    actor_role: str,
    action: str,
    session_id: Optional[str] = None,
    target_roll_no: Optional[str] = None,
    details: Optional[Dict[str, Any]] = None,
) -> AuditLog:
    entry = AuditLog(
        actor_id=actor_id,
        actor_email=actor_email,
        actor_role=actor_role,
        action=action,
        session_id=session_id,
        target_roll_no=target_roll_no,
        details_json=json.dumps(details or {}, default=str),
    )
    db.add(entry)
    return entry
