"""Demo Mode seeding: NST faculty, sessions, CCTV cameras, history, and audit logs."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
from typing import List

import numpy as np
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.security import hash_password
from app.models.entities import (
    AuditLog,
    ClassSession,
    ClassroomCamera,
    SessionStudentRecord,
    StudentEmbedding,
    User,
)


DEMO_ACCOUNTS = [
    {
        "email": "ananya.mehta@nst.edu",
        "full_name": "Prof. Ananya Mehta",
        "role": "teacher",
        "password": "Password123!",
    },
    {
        "email": "vikram.rao@nst.edu",
        "full_name": "Prof. Vikram Rao",
        "role": "teacher",
        "password": "Password123!",
    },
    {
        "email": "admin@nst.edu",
        "full_name": "Dr. Kavita Deshmukh (Admin)",
        "role": "admin",
        "password": "Admin123!",
    },
    {
        "email": "dean.viewer@nst.edu",
        "full_name": "Academic Office (Viewer)",
        "role": "viewer",
        "password": "Viewer123!",
    },
]

DEMO_ROSTER = [
    ("2024CS001", "Aarav Sharma"),
    ("2024CS002", "Priya Patel"),
    ("2024CS003", "Rohan Verma"),
    ("2024CS004", "Ananya Iyer"),
    ("2024CS005", "Kabir Nair"),
    ("2024CS006", "Sneha Kulkarni"),
    ("2024CS007", "Aditya Joshi"),
    ("2024CS008", "Meera Krishnan"),
]


def _deterministic_unit_embedding(seed_text: str, dim: int = 512) -> List[float]:
    seed = abs(hash(seed_text)) % (2**32)
    rng = np.random.default_rng(seed)
    vec = rng.normal(0, 1, size=dim).astype(np.float32)
    norm = float(np.linalg.norm(vec))
    return (vec / max(norm, 1e-8)).tolist()


def seed_demo_data(db: Session, settings: Settings | None = None) -> None:
    """Populate realistic Newton School of Technology demo records if empty."""
    cfg = settings or get_settings()
    if not cfg.demo_mode:
        return

    # 1. Users
    users_by_email: dict[str, User] = {}
    for acct in DEMO_ACCOUNTS:
        user = db.query(User).filter(User.email == acct["email"]).first()
        if user is None:
            user = User(
                email=acct["email"],
                full_name=acct["full_name"],
                password_hash=hash_password(acct["password"]),
                role=acct["role"],
                is_active=True,
            )
            db.add(user)
            db.flush()
        users_by_email[acct["email"]] = user

    # 2. Student embeddings (real ArcFace vectors when sample images & model cached)
    if db.query(StudentEmbedding).count() == 0:
        try_sync_sample_embeddings(db, cfg)
        existing_rolls = {r[0] for r in db.query(StudentEmbedding.roll_no).all()}
        for roll_no, name in DEMO_ROSTER:
            if roll_no in existing_rolls:
                continue
            record = StudentEmbedding(
                roll_no=roll_no,
                name=name,
                model_name=cfg.insightface_model_pack,
            )
            record.set_embedding(_deterministic_unit_embedding(f"{roll_no}:{name}"))
            db.add(record)

    # 3. Classroom CCTV & Facial Recognition Cameras
    if db.query(ClassroomCamera).count() == 0:
        db.add_all(
            [
                ClassroomCamera(
                    name="LH-302 Front Podium CCTV",
                    room="LH-302",
                    camera_type="demo_cctv",
                    stream_url="demo://lh-302",
                    is_active=True,
                    last_status="online",
                ),
                ClassroomCamera(
                    name="LH-105 Back-Row Angle CCTV",
                    room="LH-105",
                    camera_type="demo_cctv",
                    stream_url="demo://lh-105-retake",
                    is_active=True,
                    last_status="online",
                ),
                ClassroomCamera(
                    name="LH-204 RTSP Dome Camera",
                    room="LH-204",
                    camera_type="rtsp_cctv",
                    stream_url="rtsp://cctv-lh204.campus.nst.edu:554/stream1",
                    is_active=True,
                    last_status="idle",
                ),
            ]
        )

    # 4. Class sessions
    if db.query(ClassSession).count() > 0:
        db.commit()
        return

    ananya = users_by_email["ananya.mehta@nst.edu"]
    vikram = users_by_email["vikram.rao@nst.edu"]
    now = datetime.now(timezone.utc)
    today_09 = now.replace(hour=9, minute=0, second=0, microsecond=0)
    today_11 = now.replace(hour=11, minute=0, second=0, microsecond=0)

    sessions_spec = [
        {
            "id": "CS201-TODAY-0900",
            "course_code": "CS201",
            "course_name": "Data Structures & Algorithms",
            "section": "Sec A",
            "room": "LH-302",
            "teacher": ananya,
            "scheduled_at": today_09,
            "status": "pending_photo",
            "kent_present_count": 4,
            "seen_in_class_count": 0,
            "flagged_count": 0,
            "missed_scan_count": 0,
            "unknown_face_count": 0,
            "records": [
                ("2024CS001", "Aarav Sharma", "present", False, None, "suspected_proxy", "pending"),
                ("2024CS002", "Priya Patel", "present", False, None, "suspected_proxy", "pending"),
                ("2024CS003", "Rohan Verma", "present", False, None, "suspected_proxy", "pending"),
                ("2024CS004", "Ananya Iyer", "present", False, None, "suspected_proxy", "pending"),
            ],
        },
        {
            "id": "AI202-TODAY-1100",
            "course_code": "AI202",
            "course_name": "Applied Machine Learning",
            "section": "Sec B",
            "room": "LH-105",
            "teacher": ananya,
            "scheduled_at": today_11,
            "status": "in_review",
            "kent_present_count": 4,
            "seen_in_class_count": 5,
            "flagged_count": 1,
            "missed_scan_count": 1,
            "unknown_face_count": 1,
            "records": [
                ("2024CS001", "Aarav Sharma", "present", True, 0.96, "verified", "auto_verified"),
                ("2024CS002", "Priya Patel", "present", True, 0.95, "verified", "auto_verified"),
                ("2024CS003", "Rohan Verma", "present", True, 0.93, "verified", "auto_verified"),
                ("2024CS004", "Ananya Iyer", "present", False, 0.0, "suspected_proxy", "pending"),
                ("2024CS005", "Kabir Nair", "not_listed", True, 0.90, "missed_scan", "pending"),
            ],
        },
        {
            "id": "CS205-TODAY-1000",
            "course_code": "CS205",
            "course_name": "Computer Networks",
            "section": "Sec C",
            "room": "LH-204",
            "teacher": vikram,
            "scheduled_at": today_09 + timedelta(hours=1),
            "status": "in_review",
            "kent_present_count": 5,
            "seen_in_class_count": 4,
            "flagged_count": 1,
            "missed_scan_count": 0,
            "unknown_face_count": 0,
            "records": [
                ("2024CS001", "Aarav Sharma", "present", True, 0.76, "verified", "auto_verified"),
                ("2024CS002", "Priya Patel", "present", True, 0.72, "verified", "auto_verified"),
                ("2024CS003", "Rohan Verma", "present", True, 0.68, "verified", "auto_verified"),
                ("2024CS004", "Ananya Iyer", "present", True, 0.66, "verified", "auto_verified"),
                ("2024CS005", "Kabir Nair", "present", False, 0.14, "suspected_proxy", "pending"),
            ],
        },
    ]

    history_offsets = [
        ("CS201-D1", "CS201", "Data Structures & Algorithms", "Sec A", "LH-302", ananya, 1, 8, 7, 1, 0),
        ("AI202-D2", "AI202", "Applied Machine Learning", "Sec B", "LH-105", ananya, 2, 8, 8, 0, 0),
        ("CS201-D3", "CS201", "Data Structures & Algorithms", "Sec A", "LH-302", ananya, 3, 7, 5, 2, 1),
        ("CS201-D4", "CS201", "Data Structures & Algorithms", "Sec A", "LH-302", ananya, 4, 8, 7, 1, 0),
        ("CS205-D2", "CS205", "Computer Networks", "Sec C", "LH-204", vikram, 2, 6, 5, 1, 0),
    ]

    for sid, code, cname, sec, room, teacher, days_ago, kent_cnt, seen_cnt, flag_cnt, missed_cnt in history_offsets:
        sched = (now - timedelta(days=days_ago)).replace(hour=10, minute=0, second=0, microsecond=0)
        recs = []
        for idx, (roll_no, name) in enumerate(DEMO_ROSTER[:kent_cnt]):
            if idx < kent_cnt - flag_cnt:
                recs.append((roll_no, name, "present", True, 0.72 - idx * 0.02, "verified", "auto_verified"))
            else:
                recs.append((roll_no, name, "present", False, 0.18, "suspected_proxy", "rejected"))
        sessions_spec.append(
            {
                "id": sid,
                "course_code": code,
                "course_name": cname,
                "section": sec,
                "room": room,
                "teacher": teacher,
                "scheduled_at": sched,
                "status": "finalized",
                "kent_present_count": kent_cnt,
                "seen_in_class_count": seen_cnt,
                "flagged_count": flag_cnt,
                "missed_scan_count": missed_cnt,
                "unknown_face_count": 0,
                "finalized_at": sched + timedelta(minutes=25),
                "finalized_by_id": teacher.id,
                "photo_deleted_at": sched + timedelta(hours=24),
                "records": recs,
            }
        )

    for item in sessions_spec:
        session = ClassSession(
            id=item["id"],
            course_code=item["course_code"],
            course_name=item["course_name"],
            section=item["section"],
            room=item["room"],
            teacher_id=item["teacher"].id,
            scheduled_at=item["scheduled_at"],
            status=item["status"],
            kent_present_count=item["kent_present_count"],
            seen_in_class_count=item["seen_in_class_count"],
            flagged_count=item["flagged_count"],
            missed_scan_count=item["missed_scan_count"],
            unknown_face_count=item["unknown_face_count"],
            finalized_at=item.get("finalized_at"),
            finalized_by_id=item.get("finalized_by_id"),
            photo_deleted_at=item.get("photo_deleted_at"),
            match_threshold_used=cfg.face_match_threshold,
        )
        db.add(session)
        db.flush()

        for roll_no, sname, kstatus, seen, conf, cat, dec in item["records"]:
            db.add(
                SessionStudentRecord(
                    session_id=session.id,
                    roll_no=roll_no,
                    student_name=sname,
                    kent_status=kstatus,
                    seen_in_photo=seen,
                    confidence=conf,
                    bbox_json=None,
                    category=cat,
                    decision=dec,
                    decided_by_id=item["teacher"].id if dec in {"approved", "rejected"} else None,
                    decided_at=item.get("finalized_at") if dec in {"approved", "rejected"} else None,
                )
            )

    db.add(
        AuditLog(
            actor_id=ananya.id,
            actor_email=ananya.email,
            actor_role=ananya.role,
            action="finalize_session",
            session_id="CS201-D1",
            details_json=json.dumps({"kent_present": 8, "verified": 7, "rejected": 1}),
        )
    )
    db.commit()

    demo_photo = Path(cfg.enroll_dir).parent / "class_photos" / "classroom_demo.jpg"
    demo_csv = Path(cfg.kent_csv_dir) / "default.csv"
    model_dir = cfg.insightface_root_path / "models" / cfg.insightface_model_pack
    ai_sess = db.query(ClassSession).filter(ClassSession.id == "AI202-TODAY-1100").first()
    if (
        ai_sess is not None
        and not ai_sess.photo_path
        and demo_photo.exists()
        and demo_csv.exists()
        and model_dir.exists()
    ):
        from app.services.attendance import process_session_photo_upload

        process_session_photo_upload(
            db=db,
            session=ai_sess,
            actor=ananya,
            image_bytes=demo_photo.read_bytes(),
            original_filename="classroom_demo.jpg",
            kent_csv_bytes=demo_csv.read_bytes(),
            settings=cfg,
        )


def try_sync_sample_embeddings(db: Session, settings: Settings | None = None) -> int:
    cfg = settings or get_settings()
    model_dir = cfg.insightface_root_path / "models" / cfg.insightface_model_pack
    enroll_path = Path(cfg.enroll_dir)
    if not model_dir.exists() or not enroll_path.exists():
        return 0
    images = [
        p for p in enroll_path.iterdir()
        if p.is_file() and p.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"}
    ]
    if not images:
        return 0

    from app.cli.enroll import enroll_directory
    from app.engine.face_engine import get_face_engine

    enrolled = enroll_directory(enroll_path, db=db, engine=get_face_engine(), clear_existing=False)
    return len(enrolled)
