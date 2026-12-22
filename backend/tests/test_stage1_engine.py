"""Stage 1 & matching engine tests using both unit vectors and synthetic sample images."""

from __future__ import annotations

from pathlib import Path
import numpy as np
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.cli.enroll import enroll_directory, parse_enrollment_filename
from app.cli.verify import run_verification
from app.core.database import Base
from app.engine.face_engine import FaceEngine
from app.engine.matcher import (
    DetectedFace,
    EnrolledStudent,
    KentStudentRecord,
    compare_with_kent,
    cosine_similarity,
    match_faces,
    parse_kent_csv,
)
from app.models.entities import StudentEmbedding


PROJECT_ROOT = Path(__file__).resolve().parents[2]
SAMPLE_ENROLL_DIR = PROJECT_ROOT / "sample_data" / "enroll"
SAMPLE_CLASS_PHOTO = PROJECT_ROOT / "sample_data" / "class_photos" / "classroom_demo.jpg"
SAMPLE_EMPTY_PHOTO = PROJECT_ROOT / "sample_data" / "class_photos" / "empty_hall_no_faces.jpg"
SAMPLE_KENT_CSV = PROJECT_ROOT / "sample_data" / "kent" / "CS201-TODAY-0900.csv"


def _unit(vec: list[float]) -> np.ndarray:
    arr = np.asarray(vec, dtype=np.float32)
    return arr / np.linalg.norm(arr)


def test_parse_enrollment_filename():
    assert parse_enrollment_filename(Path("2024CS001_Aarav_Sharma.jpg")) == ("2024CS001", "Aarav Sharma")
    assert parse_enrollment_filename(Path("2024CS002_Priya Patel.jpg")) == ("2024CS002", "Priya Patel")
    with pytest.raises(ValueError):
        parse_enrollment_filename(Path("invalidname.jpg"))


def test_unique_one_to_one_matching_and_unknown_label():
    s1 = EnrolledStudent("R1", "Alice", _unit([1.0, 0.0, 0.0]))
    s2 = EnrolledStudent("R2", "Bob", _unit([0.8, 0.6, 0.0]))

    # Face 0 matches s1 strongly (1.0); Face 1 has slightly higher similarity to s1 (0.9)
    # than s2 (0.86), so optimal 1-to-1 matching pairs Face 0 -> s1 and Face 1 -> s2.
    # Face 2 is orthogonal and must be labelled "unknown".
    faces = [
        DetectedFace(0, (10, 10, 50, 50), 0.99, _unit([0.99, 0.05, 0.0])),
        DetectedFace(1, (80, 10, 120, 50), 0.98, _unit([0.92, 0.39, 0.0])),
        DetectedFace(2, (160, 10, 200, 50), 0.95, _unit([0.0, 0.0, 1.0])),
    ]

    matches = match_faces(faces, [s1, s2], threshold=0.4)
    matched_rolls = [m.roll_no for m in matches if m.matched]
    assert len(matched_rolls) == len(set(matched_rolls)) == 2
    assert matches[0].roll_no == "R1"
    assert matches[1].roll_no == "R2"
    assert matches[2].matched is False
    assert matches[2].name == "unknown"
    assert matches[2].roll_no is None


def test_cosine_similarity_threshold_blocks_duplicate_assignment():
    s1 = EnrolledStudent("R1", "Only Student", _unit([1.0, 0.0, 0.0]))
    faces = [
        DetectedFace(0, (0, 0, 40, 40), 0.99, _unit([0.98, 0.19, 0.0])),
        DetectedFace(1, (50, 0, 90, 40), 0.95, _unit([0.95, 0.31, 0.0])),
    ]
    matches = match_faces(faces, [s1], threshold=0.4)
    assert sum(1 for m in matches if m.matched) == 1
    assert matches[0].matched is True
    assert matches[1].matched is False
    assert matches[1].name == "unknown"


def test_compare_with_kent_categories():
    enrolled = [
        EnrolledStudent("R1", "Verified Student", _unit([1.0, 0.0])),
        EnrolledStudent("R2", "Proxy Suspect", _unit([0.0, 1.0])),
        EnrolledStudent("R3", "Missed Scanner", _unit([-1.0, 0.0])),
    ]
    matches = match_faces(
        [
            DetectedFace(0, (10, 10, 40, 40), 0.99, _unit([1.0, 0.0])),
            DetectedFace(1, (50, 10, 80, 40), 0.99, _unit([-1.0, 0.0])),
            DetectedFace(2, (90, 10, 120, 40), 0.99, _unit([0.0, -1.0])),
        ],
        enrolled,
        threshold=0.4,
    )
    kent = [
        KentStudentRecord("R1", "present", "Verified Student", True),
        KentStudentRecord("R2", "present", "Proxy Suspect", True),
        KentStudentRecord("R3", "absent", "Missed Scanner", False),
    ]
    comp = compare_with_kent(matches, kent, enrolled_students=enrolled)
    assert [m.roll_no for m in comp.verified] == ["R1"]
    assert [r.roll_no for r in comp.suspected_proxy] == ["R2"]
    assert [m.roll_no for m in comp.missed_scan] == ["R3"]
    assert len(comp.unknown_faces) == 1
    assert cosine_similarity(_unit([1, 0]), _unit([1, 0])) == pytest.approx(1.0)


def test_real_insightface_enrollment_and_classroom_verification(tmp_path: Path):
    if not (SAMPLE_ENROLL_DIR.exists() and SAMPLE_CLASS_PHOTO.exists()):
        pytest.skip("Sample synthetic images not present")

    db_path = tmp_path / "stage1.db"
    engine_sql = create_engine(f"sqlite:///{db_path}")
    Base.metadata.create_all(bind=engine_sql)
    SessionTest = sessionmaker(bind=engine_sql)

    face_engine = FaceEngine()
    output_img = tmp_path / "annotated.jpg"

    with SessionTest() as db:
        enrolled = enroll_directory(SAMPLE_ENROLL_DIR, db=db, engine=face_engine, clear_existing=True)
        assert len(enrolled) == 5
        stored = db.query(StudentEmbedding).all()
        assert len(stored) == 5
        # Ensure embeddings only—no raw photo columns or binary blobs stored
        assert all(row.embedding_dim == 512 for row in stored)

        comp = run_verification(
            photo_path=SAMPLE_CLASS_PHOTO,
            kent_csv_path=SAMPLE_KENT_CSV,
            output_path=output_img,
            db=db,
            engine=face_engine,
            threshold=0.4,
            det_size=(1280, 1280),
        )
        assert comp.kent_present_count == 4
        assert comp.seen_in_class_count == 5
        assert {m.roll_no for m in comp.verified} == {"2024CS001", "2024CS002", "2024CS003"}
        assert {r.roll_no for r in comp.suspected_proxy} == {"2024CS004"}
        assert {m.roll_no for m in comp.missed_scan} == {"2024CS005"}
        assert len(comp.unknown_faces) == 1
        assert comp.unknown_faces[0].name == "unknown"
        assert output_img.exists() and output_img.stat().st_size > 10_000

        # Empty hall returns zero faces without crashing
        no_faces, _, _ = face_engine.detect_faces(SAMPLE_EMPTY_PHOTO)
        assert no_faces == []

    kent_parsed = parse_kent_csv(SAMPLE_KENT_CSV)
    assert len(kent_parsed) == 5
