"""Stage 4 tests: KentAdapter, OidcAuthProvider, and HMAC-signed finalize webhooks."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path

import httpx
import jwt
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.adapters.auth import AuthError, OidcAuthProvider
from app.adapters.kent import ApiKentAdapter, CsvKentAdapter
from app.core.config import Settings
from app.core.database import Base
from app.core.security import verify_webhook_signature
from app.services.webhook import dispatch_finalize_webhook


PROJECT_ROOT = Path(__file__).resolve().parents[2]
MAPPING_PATH = PROJECT_ROOT / "config" / "kent_field_mapping.example.json"


def test_csv_kent_adapter(tmp_path: Path):
    csv_file = tmp_path / "CS301.csv"
    csv_file.write_text("roll_no,name,status\nR1,Aarav,present\nR2,Priya,absent\n", encoding="utf-8")
    adapter = CsvKentAdapter(tmp_path)
    present = adapter.get_present_students("CS301")
    assert len(present) == 1
    assert present[0].roll_no == "R1"
    details = adapter.get_session_details("CS301")
    assert details.session_id == "CS301"


def test_api_kent_adapter_with_field_mapping():
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/sessions/CS401/attendance":
            return httpx.Response(
                200,
                json={
                    "data": {
                        "students": [
                            {
                                "student_roll_number": "2024CS010",
                                "full_name": "Neha Singh",
                                "attendance_status": "marked",
                            },
                            {
                                "student_roll_number": "2024CS011",
                                "full_name": "Dev Kapoor",
                                "attendance_status": "absent",
                            },
                        ]
                    }
                },
            )
        if request.url.path == "/api/sessions/CS401":
            return httpx.Response(
                200,
                json={
                    "data": {
                        "session": {
                            "id": "CS401",
                            "course_code": "CS401",
                            "course_name": "Distributed Systems",
                            "section": "Sec A",
                            "room_number": "LH-401",
                            "faculty_email": "prof@nst.edu",
                            "start_time": "2026-12-03T09:00:00Z",
                        }
                    }
                },
            )
        return httpx.Response(404)

    adapter = ApiKentAdapter(
        base_url="https://kent.example.edu",
        api_token="secret-token",
        mapping_file=MAPPING_PATH,
        transport=httpx.MockTransport(handler),
    )

    present = adapter.get_present_students("CS401")
    assert len(present) == 1
    assert present[0].roll_no == "2024CS010"
    assert present[0].name == "Neha Singh"

    details = adapter.get_session_details("CS401")
    assert details.course_name == "Distributed Systems"
    assert details.room == "LH-401"


def test_oidc_auth_provider_jwt_validation_and_provisioning(tmp_path: Path):
    engine = create_engine(f"sqlite:///{tmp_path / 'oidc.db'}")
    Base.metadata.create_all(bind=engine)
    SessionTest = sessionmaker(bind=engine)

    idp_secret = "super-secret-idp-signing-key-32bytes"
    cfg = Settings(
        auth_provider="oidc",
        oidc_issuer_url="https://sso.nst.edu",
        oidc_audience="proxyguard-portal",
        oidc_role_claim="roles",
        oidc_default_role="teacher",
    )
    provider = OidcAuthProvider(
        settings=cfg,
        verification_key=idp_secret,
        algorithms=["HS256"],
    )

    now = datetime.now(timezone.utc)
    valid_token = jwt.encode(
        {
            "sub": "sso-user-42",
            "email": "sso.faculty@nst.edu",
            "name": "Prof. Siddharth Jain",
            "roles": ["teacher"],
            "iss": "https://sso.nst.edu",
            "aud": "proxyguard-portal",
            "iat": int(now.timestamp()),
            "exp": int((now + timedelta(minutes=30)).timestamp()),
        },
        idp_secret,
        algorithm="HS256",
    )

    with SessionTest() as db:
        identity = provider.verify_bearer_token(db, valid_token)
        assert identity.email == "sso.faculty@nst.edu"
        assert identity.role == "teacher"
        assert identity.provider == "oidc"

        # Wrong audience must be rejected
        bad_aud = jwt.encode(
            {
                "email": "x@nst.edu",
                "iss": "https://sso.nst.edu",
                "aud": "wrong-app",
                "exp": int((now + timedelta(minutes=10)).timestamp()),
            },
            idp_secret,
            algorithm="HS256",
        )
        with pytest.raises(AuthError):
            provider.verify_bearer_token(db, bad_aud)


def test_signed_finalize_webhook_hmac():
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["headers"] = dict(request.headers)
        captured["body"] = request.content
        return httpx.Response(200, json={"ok": True})

    cfg = Settings(
        finalize_webhook_url="https://portal.nst.edu/webhooks/attendance",
        finalize_webhook_secret="portal-hmac-secret-key",
    )
    result = dispatch_finalize_webhook(
        {"session": {"id": "CS201-TODAY-0900"}, "attendance": []},
        settings=cfg,
        transport=httpx.MockTransport(handler),
    )

    assert result.delivered is True
    assert result.status_code == 200
    sig = captured["headers"]["x-proxyguard-signature"]
    assert verify_webhook_signature(
        captured["body"], sig, "portal-hmac-secret-key"
    )
    assert not verify_webhook_signature(
        captured["body"], sig, "wrong-secret"
    )
