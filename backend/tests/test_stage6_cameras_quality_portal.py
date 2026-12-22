"""Tests for enhanced multi-angle matching, scan quality retake zones, CCTV capture, and Newton Portal connector."""

from __future__ import annotations

from io import BytesIO
from pathlib import Path

from fastapi.testclient import TestClient
import numpy as np
from PIL import Image
import pytest

from app.core.config import get_settings
from app.core.database import init_db
from app.engine.matcher import DetectedFace, EnrolledStudent, match_faces
from app.engine.quality import analyze_scan_quality
from app.models.entities import StudentEmbedding
from app.services.demo_seed import seed_demo_data


def _unit(vec: list[float]) -> np.ndarray:
    arr = np.asarray(vec, dtype=np.float32)
    return arr / np.linalg.norm(arr)


def _jpeg_bytes() -> bytes:
    buf = BytesIO()
    Image.new("RGB", (960, 540), color=(235, 240, 245)).save(buf, format="JPEG")
    return buf.getvalue()


def test_multi_embedding_student_matching():
    # Student has frontal template [1, 0, 0] and angled profile template [0, 1, 0]
    s1 = EnrolledStudent(
        roll_no="2024CS001",
        name="Aarav Sharma",
        embedding=_unit([1.0, 0.0, 0.0]),
        extra_embeddings=(_unit([0.0, 1.0, 0.0]),),
    )
    face_profile = DetectedFace(
        face_index=0,
        bbox=(40, 40, 120, 120),
        det_score=0.92,
        embedding=_unit([0.05, 0.99, 0.0]),
    )
    matches = match_faces([face_profile], [s1], threshold=0.4)
    assert matches[0].matched is True
    assert matches[0].roll_no == "2024CS001"
    assert matches[0].similarity > 0.95


def test_scan_quality_retake_zone_detection():
    # One sharp front-left face and one blurry tiny back-right face
    sharp = DetectedFace(0, (100, 320, 220, 440), 0.95, _unit([1, 0]), blur_score=140.0)
    blurry_back_right = DetectedFace(1, (1620, 390, 1646, 416), 0.55, _unit([0, 1]), blur_score=15.0)
    students = [EnrolledStudent("R1", "Student One", _unit([1, 0]))]

    matches = match_faces([sharp, blurry_back_right], students, threshold=0.4)
    report = analyze_scan_quality(matches, image_width=1920, image_height=1080, kent_present_count=2)

    assert report.faces_detected == 2
    assert report.readable_faces == 1
    assert report.low_clarity_faces == 1
    assert report.retake_recommended is True
    assert len(report.retake_zones) >= 1
    assert "Back-right" in report.retake_zones[0].label
    assert len(report.flat_room_tips) >= 4


def test_cctv_capture_retake_merge_and_portal_endpoints(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'portal_cctv.db'}")
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path / "uploads"))
    monkeypatch.setenv("ANNOTATED_DIR", str(tmp_path / "annotated"))
    monkeypatch.setenv("DEMO_MODE", "true")
    get_settings.cache_clear()

    import app.core.database as db_mod
    from sqlalchemy.orm import sessionmaker

    db_mod.engine = db_mod.build_engine(f"sqlite:///{tmp_path / 'portal_cctv.db'}")
    db_mod.SessionLocal = sessionmaker(
        autocommit=False, autoflush=False, bind=db_mod.engine, class_=db_mod.Session
    )

    init_db()
    with db_mod.SessionLocal() as db:
        for idx, roll in enumerate(["2024CS001", "2024CS002", "2024CS003", "2024CS004"]):
            vec = np.zeros(512, dtype=np.float32)
            vec[idx] = 1.0
            rec = StudentEmbedding(roll_no=roll, name=f"Student {idx+1}", model_name="buffalo_l")
            rec.set_embedding(vec.tolist())
            db.add(rec)
        db.commit()
        seed_demo_data(db, get_settings())

    # Stub FaceEngine: first call detects 2024CS001 only; second (retake merge) detects 2024CS002
    call_counter = {"n": 0}

    class RetakeStubEngine:
        def detect_faces(self, _path, det_size=None, tiled=None):
            call_counter["n"] += 1
            v = np.zeros(512, dtype=np.float32)
            if call_counter["n"] == 1:
                v[0] = 1.0
                return [DetectedFace(0, (100, 100, 220, 220), 0.96, v, blur_score=110.0)], 960, 540
            v[1] = 1.0
            return [DetectedFace(0, (550, 180, 650, 280), 0.94, v, blur_score=105.0)], 960, 540

    import app.services.attendance as att_mod
    monkeypatch.setattr(att_mod, "get_face_engine", lambda: RetakeStubEngine())

    from app.main import create_app

    app = create_app()
    with TestClient(app) as client:
        login_res = client.post(
            "/api/v1/auth/login",
            json={"email": "ananya.mehta@nst.edu", "password": "Password123!"},
        )
        assert login_res.status_code == 200
        headers = {"Authorization": f"Bearer {login_res.json()['access_token']}"}

        # 1. Cameras CRUD, test, and CCTV capture
        cams = client.get("/api/v1/cameras", headers=headers).json()
        assert len(cams) >= 2
        demo_cam = next(c for c in cams if c["camera_type"] == "demo_cctv")
        test_cam = client.post(f"/api/v1/cameras/{demo_cam['id']}/test", headers=headers)
        assert test_cam.status_code == 200
        assert test_cam.json()["ok"] is True

        # Capture from CCTV into CS201-TODAY-0900 (call 1 sees 2024CS001)
        cap1 = client.post(
            f"/api/v1/cameras/{demo_cam['id']}/capture-session/CS201-TODAY-0900",
            headers=headers,
        )
        assert cap1.status_code == 200
        d1 = cap1.json()
        assert d1["scan_quality"]["faces_detected"] == 1
        assert d1["scan_quality"]["readable_faces"] == 1

        # Retake merge upload sees 2024CS002 and keeps 2024CS001 verified
        cap2 = client.post(
            "/api/v1/sessions/CS201-TODAY-0900/upload?merge=true",
            headers=headers,
            files={"photo": ("retake.jpg", _jpeg_bytes(), "image/jpeg")},
        )
        assert cap2.status_code == 200
        d2 = cap2.json()
        verified_rolls = {r["roll_no"] for r in d2["student_records"] if r["category"] == "verified"}
        assert {"2024CS001", "2024CS002"}.issubset(verified_rolls)

        # 2. Newton Portal test, sync, and push
        pt = client.post("/api/v1/portal/test", headers=headers)
        assert pt.status_code == 200
        assert pt.json()["ok"] is True

        ps = client.post("/api/v1/portal/sync?session_id=CS201-TODAY-0900", headers=headers)
        assert ps.status_code == 200
        assert ps.json()["synced"] is True

        pp = client.post("/api/v1/sessions/CS201-TODAY-0900/push-portal", headers=headers)
        assert pp.status_code == 200
        assert pp.json()["ok"] is True
