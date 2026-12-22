"""Stage 2 & 4 API tests: RBAC, teacher class isolation, audit log, retention, delete."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from io import BytesIO
from pathlib import Path
from PIL import Image
import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.core.database import SessionLocal, init_db
from app.engine.matcher import DetectedFace
from app.models.entities import AuditLog, ClassSession, StudentEmbedding
from app.services.demo_seed import seed_demo_data


def _dummy_jpeg_bytes() -> bytes:
    buf = BytesIO()
    Image.new("RGB", (800, 600), color=(240, 240, 240)).save(buf, format="JPEG")
    return buf.getvalue()


@pytest.fixture()
def api_client(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'test.db'}")
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path / "uploads"))
    monkeypatch.setenv("ANNOTATED_DIR", str(tmp_path / "annotated"))
    monkeypatch.setenv("DEMO_MODE", "true")
    monkeypatch.setenv("AUTH_PROVIDER", "local")
    monkeypatch.setenv("KENT_ADAPTER", "csv")
    get_settings.cache_clear()

    # Rebuild engine/SessionLocal bound to temp DB
    import app.core.database as db_mod
    from sqlalchemy.orm import sessionmaker

    db_mod.engine = db_mod.build_engine(f"sqlite:///{tmp_path / 'test.db'}")
    db_mod.SessionLocal = sessionmaker(
        autocommit=False, autoflush=False, bind=db_mod.engine, class_=db_mod.Session
    )

    from app.main import create_app

    init_db()
    with db_mod.SessionLocal() as db:
        # Insert synthetic deterministic students directly without invoking ONNX during API tests
        for idx, roll in enumerate(["2024CS001", "2024CS002", "2024CS003", "2024CS004"]):
            vec = np.zeros(512, dtype=np.float32)
            vec[idx] = 1.0
            rec = StudentEmbedding(roll_no=roll, name=f"Student {idx+1}", model_name="buffalo_l")
            rec.set_embedding(vec.tolist())
            db.add(rec)
        db.commit()
        seed_demo_data(db, get_settings())

    # Mock FaceEngine in attendance service so API tests stay isolated and fast
    class StubFaceEngine:
        def detect_faces(self, _path, det_size=None):
            v0 = np.zeros(512, dtype=np.float32)
            v0[0] = 1.0  # matches 2024CS001
            v1 = np.zeros(512, dtype=np.float32)
            v1[1] = 1.0  # matches 2024CS002
            v_unk = np.zeros(512, dtype=np.float32)
            v_unk[400] = 1.0  # unknown
            return (
                [
                    DetectedFace(0, (50, 50, 150, 150), 0.99, v0),
                    DetectedFace(1, (200, 50, 300, 150), 0.98, v1),
                    DetectedFace(2, (350, 50, 450, 150), 0.95, v_unk),
                ],
                800,
                600,
            )

    import app.engine.face_engine as fe_mod
    monkeypatch.setattr(fe_mod, "get_face_engine", lambda: StubFaceEngine())
    import app.services.attendance as att_mod
    monkeypatch.setattr(att_mod, "get_face_engine", lambda: StubFaceEngine())

    app = create_app()
    with TestClient(app) as client:
        yield client, db_mod.SessionLocal


def _login(client: TestClient, email: str, password: str) -> str:
    res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200
    return res.json()["access_token"]


def test_teacher_isolation_and_roles(api_client):
    client, _ = api_client
    ananya_tok = _login(client, "ananya.mehta@nst.edu", "Password123!")
    vikram_tok = _login(client, "vikram.rao@nst.edu", "Password123!")
    viewer_tok = _login(client, "dean.viewer@nst.edu", "Viewer123!")

    # Ananya sees only her own sessions (not CS205-TODAY-1000 belonging to Vikram)
    ananya_sessions = client.get(
        "/api/v1/sessions", headers={"Authorization": f"Bearer {ananya_tok}"}
    ).json()
    ananya_ids = {s["id"] for s in ananya_sessions}
    assert "CS201-TODAY-0900" in ananya_ids
    assert "CS205-TODAY-1000" not in ananya_ids

    # Teacher cannot access another teacher's session directly
    forbidden = client.get(
        "/api/v1/sessions/CS205-TODAY-1000",
        headers={"Authorization": f"Bearer {ananya_tok}"},
    )
    assert forbidden.status_code == 403

    # Vikram sees CS205-TODAY-1000
    vikram_sessions = client.get(
        "/api/v1/sessions", headers={"Authorization": f"Bearer {vikram_tok}"}
    ).json()
    assert any(s["id"] == "CS205-TODAY-1000" for s in vikram_sessions)

    # Viewer can read sessions, but cannot write/approve/upload/delete
    assert (
        client.get(
            "/api/v1/sessions", headers={"Authorization": f"Bearer {viewer_tok}"}
        ).status_code
        == 200
    )
    assert (
        client.post(
            "/api/v1/sessions/CS201-TODAY-0900/finalize",
            headers={"Authorization": f"Bearer {viewer_tok}"},
            json={"acknowledge_pending": True},
        ).status_code
        == 403
    )


def test_upload_review_decision_finalize_export_and_audit(api_client):
    client, _ = api_client
    tok = _login(client, "ananya.mehta@nst.edu", "Password123!")
    headers = {"Authorization": f"Bearer {tok}"}

    kent_csv = b"roll_no,status\n2024CS001,present\n2024CS002,present\n2024CS003,present\n"
    upload_res = client.post(
        "/api/v1/sessions/CS201-TODAY-0900/upload",
        headers=headers,
        files={
            "photo": ("room.jpg", _dummy_jpeg_bytes(), "image/jpeg"),
            "kent_csv": ("kent.csv", kent_csv, "text/csv"),
        },
    )
    assert upload_res.status_code == 200
    data = upload_res.json()
    assert data["kent_present_count"] == 3
    assert data["seen_in_class_count"] == 3  # 2 matched + 1 unknown
    assert data["flagged_count"] == 1  # 2024CS003 not seen

    # Approve flagged student 2024CS003
    dec_res = client.post(
        "/api/v1/sessions/CS201-TODAY-0900/records/2024CS003/decision",
        headers=headers,
        json={"decision": "approved", "note": "Sitting near pillar"},
    )
    assert dec_res.status_code == 200
    rec = next(r for r in dec_res.json()["student_records"] if r["roll_no"] == "2024CS003")
    assert rec["decision"] == "approved"

    # Finalize
    fin_res = client.post(
        "/api/v1/sessions/CS201-TODAY-0900/finalize",
        headers=headers,
        json={"acknowledge_pending": True},
    )
    assert fin_res.status_code == 200
    assert fin_res.json()["status"] == "finalized"

    # Exports
    csv_res = client.get("/api/v1/sessions/CS201-TODAY-0900/export?format=csv", headers=headers)
    assert csv_res.status_code == 200
    assert "2024CS003" in csv_res.text

    json_res = client.get("/api/v1/sessions/CS201-TODAY-0900/export?format=json", headers=headers)
    assert json_res.status_code == 200
    assert json_res.json()["schema_version"] == "attendanceguard.attendance.v1"

    # Audit log captures upload, approve, finalize
    audit = client.get("/api/v1/audit?session_id=CS201-TODAY-0900", headers=headers).json()
    actions = {a["action"] for a in audit}
    assert {"upload_photo", "approve_flag", "finalize_session"}.issubset(actions)


def test_admin_delete_student_and_retention_purge(api_client):
    client, SessionTest = api_client
    teacher_tok = _login(client, "ananya.mehta@nst.edu", "Password123!")
    admin_tok = _login(client, "admin@nst.edu", "Admin123!")

    # Non-admin cannot delete student data
    assert (
        client.delete(
            "/api/v1/students/2024CS001",
            headers={"Authorization": f"Bearer {teacher_tok}"},
        ).status_code
        == 403
    )

    # Admin deletes student embedding data
    del_res = client.delete(
        "/api/v1/students/2024CS001",
        headers={"Authorization": f"Bearer {admin_tok}"},
    )
    assert del_res.status_code == 200
    assert del_res.json()["deleted"] is True

    # Upload a photo then expire its retention deadline and verify purge removes files
    client.post(
        "/api/v1/sessions/CS201-TODAY-0900/upload",
        headers={"Authorization": f"Bearer {admin_tok}"},
        files={"photo": ("room.jpg", _dummy_jpeg_bytes(), "image/jpeg")},
    )
    with SessionTest() as db:
        sess = db.query(ClassSession).filter(ClassSession.id == "CS201-TODAY-0900").first()
        assert sess is not None and sess.photo_path is not None
        saved_photo = Path(sess.photo_path)
        assert saved_photo.exists()
        sess.photo_expires_at = datetime.now(timezone.utc) - timedelta(hours=1)
        db.commit()

    purge_res = client.post(
        "/api/v1/maintenance/purge-photos",
        headers={"Authorization": f"Bearer {admin_tok}"},
    )
    assert purge_res.status_code == 200
    assert purge_res.json()["files_deleted"] >= 1
    assert not saved_photo.exists()

    with SessionTest() as db:
        actions = {a.action for a in db.query(AuditLog).all()}
        assert "delete_student_data" in actions
        assert "purge_expired_photos" in actions
