"""CLI enrollment script: read <roll_no>_<name>.jpg and store embeddings only."""

from __future__ import annotations

import argparse
from collections import defaultdict
from pathlib import Path
from typing import Dict, List, Tuple

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import SessionLocal, init_db
from app.engine.face_engine import FaceEngine, FaceEngineError
from app.models.entities import StudentEmbedding


SUPPORTED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}


def parse_enrollment_filename(path: Path) -> Tuple[str, str]:
    """Parse '<roll_no>_<name>.jpg' (or '<roll_no>_<name>__2.jpg') into (roll_no, name)."""
    stem = path.stem.strip()
    if "__" in stem:
        stem = stem.split("__", 1)[0]
    if "_" not in stem:
        raise ValueError(
            f"Invalid filename '{path.name}': expected format '<roll_no>_<name>.jpg'"
        )
    roll_no, raw_name = stem.split("_", 1)
    roll_no = roll_no.strip()
    name = " ".join(part for part in raw_name.replace("_", " ").split() if part)
    if not roll_no or not name:
        raise ValueError(
            f"Invalid filename '{path.name}': both roll_no and name must be non-empty"
        )
    return roll_no, name


def enroll_directory(
    enroll_dir: Path,
    db: Session,
    engine: FaceEngine,
    clear_existing: bool = False,
) -> List[Tuple[str, str]]:
    """Enroll all portraits in ``enroll_dir`` (supports multiple photos per roll_no)."""
    if not enroll_dir.exists():
        raise FileNotFoundError(f"Enrollment directory does not exist: {enroll_dir}")

    if clear_existing:
        db.query(StudentEmbedding).delete()
        db.commit()

    image_files = sorted(
        p for p in enroll_dir.iterdir()
        if p.is_file() and p.suffix.lower() in SUPPORTED_EXTENSIONS
    )
    grouped_vectors: Dict[str, List[List[float]]] = defaultdict(list)
    names_by_roll: Dict[str, str] = {}
    model_name = get_settings().insightface_model_pack

    for image_path in image_files:
        roll_no, name = parse_enrollment_filename(image_path)
        embedding = engine.extract_primary_embedding(image_path)
        grouped_vectors[roll_no].append(embedding.tolist())
        names_by_roll[roll_no] = name

    enrolled: List[Tuple[str, str]] = []
    for roll_no, vectors in grouped_vectors.items():
        name = names_by_roll[roll_no]
        existing = (
            db.query(StudentEmbedding)
            .filter(StudentEmbedding.roll_no == roll_no)
            .first()
        )
        if existing is None:
            record = StudentEmbedding(roll_no=roll_no, name=name, model_name=model_name)
            record.set_embeddings(vectors)
            db.add(record)
        else:
            existing.name = name
            existing.model_name = model_name
            existing.set_embeddings(vectors)
        enrolled.append((roll_no, name))

    db.commit()
    return enrolled


def main(argv: list[str] | None = None) -> int:
    settings = get_settings()
    parser = argparse.ArgumentParser(
        description="Enroll student face embeddings from <roll_no>_<name>.jpg files."
    )
    parser.add_argument(
        "--enroll-dir",
        type=Path,
        default=Path(settings.enroll_dir),
        help="Directory containing <roll_no>_<name>.jpg student portraits.",
    )
    parser.add_argument(
        "--clear",
        action="store_true",
        help="Clear existing stored embeddings before enrolling.",
    )
    args = parser.parse_args(argv)

    init_db()
    engine = FaceEngine(settings)
    with SessionLocal() as db:
        try:
            enrolled = enroll_directory(
                enroll_dir=args.enroll_dir,
                db=db,
                engine=engine,
                clear_existing=args.clear,
            )
        except (FileNotFoundError, ValueError, FaceEngineError) as exc:
            print(f"Enrollment failed: {exc}")
            return 1

    print(f"Enrolled {len(enrolled)} student embeddings (raw photos not stored in DB):")
    for roll_no, name in enrolled:
        print(f"  - {roll_no}: {name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
