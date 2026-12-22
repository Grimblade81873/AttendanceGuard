"""Signed HMAC-SHA256 webhook delivery when a teacher finalizes attendance."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import json
from typing import Any, Dict, Optional

import httpx

from app.core.config import Settings, get_settings
from app.core.security import sign_webhook_payload


@dataclass(frozen=True)
class WebhookDispatchResult:
    delivered: bool
    status_label: str
    status_code: Optional[int] = None
    signature: Optional[str] = None
    error: Optional[str] = None


def dispatch_finalize_webhook(
    payload: Dict[str, Any],
    settings: Optional[Settings] = None,
    transport: Optional[httpx.BaseTransport] = None,
) -> WebhookDispatchResult:
    """POST finalized session attendance JSON signed with X-AttendanceGuard-Signature."""
    cfg = settings or get_settings()
    if not cfg.finalize_webhook_url:
        return WebhookDispatchResult(delivered=False, status_label="not_configured")

    timestamp = datetime.now(timezone.utc).isoformat()
    raw_body = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    signature = sign_webhook_payload(raw_body, cfg.finalize_webhook_secret)
    headers = {
        "Content-Type": "application/json",
        "X-AttendanceGuard-Event": "attendance.finalized",
        "X-AttendanceGuard-Timestamp": timestamp,
        "X-AttendanceGuard-Signature": signature,
        # Keep backwards-compatible signature header for legacy webhook receivers
        "X-ProxyGuard-Signature": signature,
    }

    try:
        with httpx.Client(
            timeout=cfg.finalize_webhook_timeout_seconds,
            transport=transport,
        ) as client:
            resp = client.post(cfg.finalize_webhook_url, content=raw_body, headers=headers)
            resp.raise_for_status()
        return WebhookDispatchResult(
            delivered=True,
            status_label=f"delivered_{resp.status_code}",
            status_code=resp.status_code,
            signature=signature,
        )
    except httpx.HTTPError as exc:
        return WebhookDispatchResult(
            delivered=False,
            status_label="failed",
            error=str(exc),
            signature=signature,
        )
