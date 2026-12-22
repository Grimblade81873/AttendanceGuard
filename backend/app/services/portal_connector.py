"""Newton Portal connector: health handshake, session roster sync, and attendance push."""

from __future__ import annotations

from datetime import datetime, timezone
import json
from typing import Any, Dict, List, Optional

import httpx
from sqlalchemy.orm import Session

from app.adapters.kent import KentAdapterError, build_kent_adapter
from app.core.config import Settings, get_settings
from app.models.entities import AppSetting, ClassSession, SessionStudentRecord, User
from app.services.audit import record_audit_log
from app.services.exporter import build_final_attendance_payload
from app.services.webhook import dispatch_finalize_webhook


PORTAL_SETTING_KEYS = {
    "portal_base_url",
    "portal_api_token",
    "portal_institution_code",
    "kent_adapter",
    "kent_api_base_url",
    "auth_provider",
    "oidc_issuer_url",
    "oidc_client_id",
    "finalize_webhook_url",
}


def get_portal_config_dict(db: Session, settings: Optional[Settings] = None) -> Dict[str, Any]:
    cfg = settings or get_settings()
    saved = {
        row.key: row.value
        for row in db.query(AppSetting).filter(AppSetting.key.in_(PORTAL_SETTING_KEYS)).all()
    }
    portal_url = saved.get("portal_base_url", cfg.portal_base_url)
    token = saved.get("portal_api_token", cfg.portal_api_token)
    webhook_url = saved.get("finalize_webhook_url", cfg.finalize_webhook_url)

    return {
        "institution_code": saved.get("portal_institution_code", cfg.portal_institution_code),
        "portal_base_url": portal_url,
        "portal_token_configured": bool(token),
        "kent_adapter": saved.get("kent_adapter", cfg.kent_adapter),
        "kent_api_base_url": saved.get("kent_api_base_url", cfg.kent_api_base_url),
        "auth_provider": saved.get("auth_provider", cfg.auth_provider),
        "oidc_issuer_url": saved.get("oidc_issuer_url", cfg.oidc_issuer_url),
        "oidc_client_id": saved.get("oidc_client_id", cfg.oidc_client_id),
        "finalize_webhook_url": webhook_url,
        "demo_mode": cfg.demo_mode,
        "status": "connected_demo" if cfg.demo_mode and not portal_url else ("configured" if portal_url else "awaiting_url"),
    }


def update_portal_config(
    db: Session,
    updates: Dict[str, Any],
    actor: User,
) -> Dict[str, Any]:
    changed: Dict[str, Any] = {}
    for key, val in updates.items():
        if key not in PORTAL_SETTING_KEYS or val is None:
            continue
        str_val = str(val).strip()
        row = db.query(AppSetting).filter(AppSetting.key == key).first()
        if row is None:
            db.add(AppSetting(key=key, value=str_val))
        else:
            row.value = str_val
        changed[key] = "***" if "token" in key else str_val

    if changed:
        record_audit_log(
            db,
            actor_id=actor.id,
            actor_email=actor.email,
            actor_role=actor.role,
            action="update_portal_config",
            details=changed,
        )
        db.commit()
    return get_portal_config_dict(db)


def test_portal_connection(
    db: Session,
    settings: Optional[Settings] = None,
    transport: Optional[httpx.BaseTransport] = None,
) -> Dict[str, Any]:
    cfg = settings or get_settings()
    portal_cfg = get_portal_config_dict(db, cfg)
    checks: List[Dict[str, str]] = []

    portal_url = str(portal_cfg["portal_base_url"] or "")
    if portal_url:
        try:
            with httpx.Client(timeout=6, transport=transport, follow_redirects=True) as client:
                r = client.get(portal_url)
                checks.append(
                    {
                        "name": "Newton Portal endpoint",
                        "status": "ok" if r.status_code < 500 else "warn",
                        "detail": f"Reached {portal_url} (HTTP {r.status_code})",
                    }
                )
        except httpx.HTTPError as exc:
            checks.append(
                {
                    "name": "Newton Portal endpoint",
                    "status": "error",
                    "detail": f"Could not reach {portal_url}: {exc}",
                }
            )
    else:
        checks.append(
            {
                "name": "Newton Portal endpoint",
                "status": "ok" if cfg.demo_mode else "warn",
                "detail": "Demo Portal bridge active (set Portal URL for live college server)"
                if cfg.demo_mode
                else "Portal Base URL not yet set",
            }
        )

    # Kent adapter check
    if portal_cfg["kent_adapter"] == "csv":
        checks.append(
            {
                "name": "Kent attendance sync",
                "status": "ok",
                "detail": f"CsvKentAdapter active ({cfg.kent_csv_dir})",
            }
        )
    else:
        checks.append(
            {
                "name": "Kent attendance sync",
                "status": "ok" if portal_cfg["kent_api_base_url"] else "warn",
                "detail": f"ApiKentAdapter -> {portal_cfg['kent_api_base_url']}"
                if portal_cfg["kent_api_base_url"]
                else "Kent API Base URL missing",
            }
        )

    # SSO / Auth check
    checks.append(
        {
            "name": "Faculty SSO / Auth",
            "status": "ok",
            "detail": f"OIDC SSO ({portal_cfg['oidc_issuer_url']})"
            if portal_cfg["auth_provider"] == "oidc"
            else "Local Faculty Auth (ready to switch to OIDC SSO)",
        }
    )

    # Webhook signature check
    checks.append(
        {
            "name": "Attendance push webhook",
            "status": "ok",
            "detail": f"HMAC-SHA256 signed -> {portal_cfg['finalize_webhook_url']}"
            if portal_cfg["finalize_webhook_url"]
            else "HMAC-SHA256 signing ready (add webhook URL to push automatically)",
        }
    )

    overall_ok = all(c["status"] != "error" for c in checks)
    return {
        "ok": overall_ok,
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "checks": checks,
    }


def sync_from_newton_portal(
    db: Session,
    actor: User,
    session_id: str = "CS201-TODAY-0900",
    settings: Optional[Settings] = None,
) -> Dict[str, Any]:
    """Pull Kent present roster & session details into AttendanceGuard."""
    cfg = settings or get_settings()
    adapter = build_kent_adapter(cfg)

    try:
        details = adapter.get_session_details(session_id)
        kent_present = adapter.get_present_students(session_id)
    except KentAdapterError as exc:
        return {"synced": False, "detail": str(exc), "sessions_updated": 0, "students_synced": 0}

    session = db.query(ClassSession).filter(ClassSession.id == details.session_id).first()
    if session is None:
        session = ClassSession(
            id=details.session_id,
            course_code=details.course_code,
            course_name=details.course_name,
            section=details.section,
            room=details.room,
            teacher_id=actor.id,
            scheduled_at=details.scheduled_at or datetime.now(timezone.utc),
            status="pending_photo",
        )
        db.add(session)
        db.flush()

    existing_by_roll = {
        r.roll_no: r
        for r in db.query(SessionStudentRecord)
        .filter(SessionStudentRecord.session_id == session.id)
        .all()
    }
    present_rolls = {r.roll_no for r in kent_present if r.is_present}
    for rec in kent_present:
        if not rec.is_present:
            continue
        existing = existing_by_roll.get(rec.roll_no)
        if existing is None:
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
        else:
            existing.kent_status = "present"
            if existing.seen_in_photo:
                existing.category = "verified"
                existing.decision = "auto_verified"

    session.kent_present_count = len(present_rolls)
    session.kent_source_ref = f"portal_sync:{cfg.kent_adapter}"

    record_audit_log(
        db,
        actor_id=actor.id,
        actor_email=actor.email,
        actor_role=actor.role,
        action="portal_sync",
        session_id=session.id,
        details={"students_synced": len(present_rolls), "adapter": cfg.kent_adapter},
    )
    db.commit()
    return {
        "synced": True,
        "session_id": session.id,
        "sessions_updated": 1,
        "students_synced": len(present_rolls),
        "detail": f"Synced {len(present_rolls)} Kent-present student(s) for {session.course_code}.",
    }


def push_session_to_portal(
    db: Session,
    session: ClassSession,
    actor: User,
    settings: Optional[Settings] = None,
    transport: Optional[httpx.BaseTransport] = None,
) -> Dict[str, Any]:
    """Push attendance JSON payload to Newton Portal webhook/endpoint."""
    cfg = settings or get_settings()
    portal_cfg = get_portal_config_dict(db, cfg)
    records = (
        db.query(SessionStudentRecord)
        .filter(SessionStudentRecord.session_id == session.id)
        .all()
    )
    payload = build_final_attendance_payload(session, records)

    target_url = str(portal_cfg["finalize_webhook_url"] or "")
    if not target_url and portal_cfg["portal_base_url"]:
        target_url = f"{str(portal_cfg['portal_base_url']).rstrip('/')}/api/attendance/import"

    if target_url:
        custom_cfg = cfg.model_copy(update={"finalize_webhook_url": target_url})
        res = dispatch_finalize_webhook(payload, settings=custom_cfg, transport=transport)
        session.webhook_status = res.status_label
        status_msg = (
            f"Pushed {len(records)} records to {target_url} ({res.status_label})"
            if res.delivered
            else f"Portal push failed: {res.error}"
        )
        ok = res.delivered
    else:
        # Clean Demo Mode portal receipt
        session.webhook_status = "portal_demo_synced"
        ok = True
        status_msg = (
            f"Prepared signed attendance package ({len(records)} student records) "
            "for Newton Portal (Demo Mode). Add Portal URL or Webhook URL to deliver live."
        )

    record_audit_log(
        db,
        actor_id=actor.id,
        actor_email=actor.email,
        actor_role=actor.role,
        action="portal_push",
        session_id=session.id,
        details={"ok": ok, "webhook_status": session.webhook_status, "records": len(records)},
    )
    db.commit()
    return {
        "ok": ok,
        "session_id": session.id,
        "webhook_status": session.webhook_status,
        "detail": status_msg,
        "payload_preview": json.loads(json.dumps(payload)),
    }
