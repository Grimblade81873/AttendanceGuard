"""CLI matching script: detect faces, compare to Kent CSV, save annotated photo."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Dict, List

import numpy as np
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import SessionLocal, init_db
from app.engine.annotator import annotate_image
from app.engine.face_engine import FaceEngine, FaceEngineError
from app.engine.matcher import (
    AttendanceComparison,
    EnrolledStudent,
    compare_with_kent,
    match_faces,
    parse_kent_csv,
)
from app.models.entities import StudentEmbedding


def load_enrolled_students(db: Session) -> List[EnrolledStudent]:
    rows = db.query(StudentEmbedding).order_by(StudentEmbedding.roll_no).all()
    return [
        EnrolledStudent(
            roll_no=row.roll_no,
            name=row.name,
            embedding=np.asarray(row.get_embedding(), dtype=np.float32),
        )
        for row in rows
    ]


def run_verification(
    photo_path: Path,
    kent_csv_path: Path,
    output_path: Path,
    db: Session,
    engine: FaceEngine,
    threshold: float,
    det_size: tuple[int, int],
) -> AttendanceComparison:
    enrolled = load_enrolled_students(db)
    detected_faces, _, _ = engine.detect_faces(photo_path, det_size=det_size)
    face_matches = match_faces(detected_faces, enrolled, threshold=threshold)
    kent_records = parse_kent_csv(kent_csv_path)
    comparison = compare_with_kent(face_matches, kent_records, enrolled_students=enrolled)

    status_by_roll: Dict[str, str] = {}
    for fm in comparison.verified:
        if fm.roll_no:
            status_by_roll[fm.roll_no] = "verified"
    for fm in comparison.missed_scan:
        if fm.roll_no:
            status_by_roll[fm.roll_no] = "missed_scan"

    annotate_image(
        image_path=photo_path,
        output_path=output_path,
        face_matches=face_matches,
        status_by_roll=status_by_roll,
    )
    return comparison


def format_report(comparison: AttendanceComparison) -> str:
    lines = [
        "=== ProxyGuard Verification Report ===",
        f"Marked present on Kent : {comparison.kent_present_count}",
        f"Faces seen in class    : {comparison.seen_in_class_count}",
        f"Matched students       : {comparison.matched_student_count}",
        f"Unknown faces          : {len(comparison.unknown_faces)}",
        "",
        f"[VERIFIED] ({len(comparison.verified)})",
    ]
    if comparison.verified:
        for fm in comparison.verified:
            lines.append(f"  + {fm.roll_no} | {fm.name} | similarity={fm.similarity:.3f}")
    else:
        lines.append("  (none)")

    lines.append("")
    lines.append(f"[SUSPECTED PROXY — Present on Kent, NOT seen in photo] ({len(comparison.suspected_proxy)})")
    if comparison.suspected_proxy:
        for rec in comparison.suspected_proxy:
            display = rec.name or "Enrolled Student"
            lines.append(f"  ! {rec.roll_no} | {display} | kent_status={rec.status} | awaiting teacher review")
    else:
        lines.append("  (none)")

    lines.append("")
    lines.append(f"[MISSED SCAN — Seen in photo, NOT on Kent] ({len(comparison.missed_scan)})")
    if comparison.missed_scan:
        for fm in comparison.missed_scan:
            lines.append(f"  ? {fm.roll_no} | {fm.name} | similarity={fm.similarity:.3f}")
    else:
        lines.append("  (none)")

    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    settings = get_settings()
    parser = argparse.ArgumentParser(
        description="Match a class photo against enrolled embeddings and compare with Kent CSV."
    )
    parser.add_argument("--photo", type=Path, required=True, help="Path to the class photo.")
    parser.add_argument("--kent-csv", type=Path, required=True, help="Path to Kent CSV (roll_no, status).")
    parser.add_argument(
        "--threshold",
        type=float,
        default=settings.face_match_threshold,
        help="Cosine similarity threshold (default: 0.4).",
    )
    parser.add_argument(
        "--det-size",
        type=int,
        default=settings.face_det_width,
        help="Square face detection size in pixels for RetinaFace (default: 1280).",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path(settings.annotated_dir) / "cli_annotated.jpg",
        help="Destination path for annotated classroom image.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Output structured JSON in addition to saving the annotated image.",
    )
    args = parser.parse_args(argv)

    init_db()
    engine = FaceEngine(settings)
    with SessionLocal() as db:
        try:
            comparison = run_verification(
                photo_path=args.photo,
                kent_csv_path=args.kent_csv,
                output_path=args.output,
                db=db,
                engine=engine,
                threshold=args.threshold,
                det_size=(args.det_size, args.det_size),
            )
        except (FileNotFoundError, ValueError, FaceEngineError) as exc:
            print(f"Verification failed: {exc}")
            return 1

    if args.json:
        payload = {
            "kent_present_count": comparison.kent_present_count,
            "seen_in_class_count": comparison.seen_in_class_count,
            "verified": [
                {"roll_no": f.roll_no, "name": f.name, "similarity": round(f.similarity, 4)}
                for f in comparison.verified
            ],
            "suspected_proxy": [
                {"roll_no": r.roll_no, "name": r.name, "kent_status": r.status}
                for r in comparison.suspected_proxy
            ],
            "missed_scan": [
                {"roll_no": f.roll_no, "name": f.name, "similarity": round(f.similarity, 4)}
                for f in comparison.missed_scan
            ],
            "unknown_faces_count": len(comparison.unknown_faces),
            "annotated_image": str(args.output),
        }
        print(json.dumps(payload, indent=2))
    else:
        print(format_report(comparison))
        print(f"\nAnnotated image saved to: {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
