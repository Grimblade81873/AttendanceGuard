"""Pure cosine-similarity 1-to-1 matching and Kent attendance reconciliation."""

from __future__ import annotations

import csv
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, List, Optional, Sequence, Tuple

import numpy as np
from scipy.optimize import linear_sum_assignment


PRESENT_STATUS_VALUES = {"present", "p", "1", "true", "yes", "marked"}


@dataclass(frozen=True)
class EnrolledStudent:
    """Enrolled student identity paired with primary + optional multi-angle embeddings."""

    roll_no: str
    name: str
    embedding: np.ndarray
    extra_embeddings: Tuple[np.ndarray, ...] = ()

    @property
    def all_embeddings(self) -> List[np.ndarray]:
        return [self.embedding, *self.extra_embeddings]


@dataclass(frozen=True)
class DetectedFace:
    """A single face detected inside a classroom image."""

    face_index: int
    bbox: Tuple[int, int, int, int]  # (x1, y1, x2, y2)
    det_score: float
    embedding: np.ndarray
    blur_score: float = 100.0


@dataclass(frozen=True)
class FaceMatch:
    """Result of matching one detected face against enrolled embeddings."""

    face_index: int
    bbox: Tuple[int, int, int, int]
    det_score: float
    roll_no: Optional[str]
    name: str  # Student name or "unknown"
    similarity: float
    matched: bool
    blur_score: float = 100.0


@dataclass(frozen=True)
class KentStudentRecord:
    """Attendance entry parsed from Kent export or adapter."""

    roll_no: str
    status: str
    name: Optional[str] = None
    is_present: bool = True


@dataclass
class AttendanceComparison:
    """Reconciled sets comparing Kent present list against classroom detections."""

    verified: List[FaceMatch] = field(default_factory=list)
    suspected_proxy: List[KentStudentRecord] = field(default_factory=list)
    missed_scan: List[FaceMatch] = field(default_factory=list)
    unknown_faces: List[FaceMatch] = field(default_factory=list)
    kent_present_count: int = 0
    seen_in_class_count: int = 0
    matched_student_count: int = 0


def l2_normalize(vector: np.ndarray) -> np.ndarray:
    """Return unit-length float32 vector; zero vector stays zero."""
    arr = np.asarray(vector, dtype=np.float32).reshape(-1)
    norm = float(np.linalg.norm(arr))
    if norm <= 1e-12:
        return np.zeros_like(arr, dtype=np.float32)
    return (arr / norm).astype(np.float32)


def cosine_similarity(vec_a: np.ndarray, vec_b: np.ndarray) -> float:
    """Compute cosine similarity in [-1, 1] between two embeddings."""
    a = l2_normalize(vec_a)
    b = l2_normalize(vec_b)
    return float(np.clip(np.dot(a, b), -1.0, 1.0))


def match_faces(
    detected_faces: Sequence[DetectedFace],
    enrolled_students: Sequence[EnrolledStudent],
    threshold: float = 0.4,
) -> List[FaceMatch]:
    """Match detected faces to enrolled students with unique 1-to-1 assignment.

    Each enrolled student can have multiple reference embeddings (different angles
    or lighting); we take the maximum similarity across a student's templates while
    enforcing strict 1-to-1 student-to-face assignment. Unmatched faces are
    labelled ``"unknown"``.
    """
    if not detected_faces:
        return []

    if not enrolled_students:
        return [
            FaceMatch(
                face_index=face.face_index,
                bbox=face.bbox,
                det_score=face.det_score,
                roll_no=None,
                name="unknown",
                similarity=0.0,
                matched=False,
                blur_score=face.blur_score,
            )
            for face in detected_faces
        ]

    num_faces = len(detected_faces)
    num_students = len(enrolled_students)

    face_matrix = np.stack([l2_normalize(f.embedding) for f in detected_faces], axis=0)
    sim_matrix = np.zeros((num_faces, num_students), dtype=np.float32)

    for j, student in enumerate(enrolled_students):
        templates = np.stack([l2_normalize(v) for v in student.all_embeddings], axis=0)
        sims = np.clip(face_matrix @ templates.T, -1.0, 1.0)
        sim_matrix[:, j] = np.max(sims, axis=1)

    ineligible_cost = 1e6
    cost_matrix = np.full((num_faces, num_students + num_faces), ineligible_cost, dtype=np.float64)

    for i in range(num_faces):
        cost_matrix[i, num_students + i] = 0.0
        for j in range(num_students):
            sim = float(sim_matrix[i, j])
            if sim >= threshold:
                cost_matrix[i, j] = -(sim + 1.0)

    row_ind, col_ind = linear_sum_assignment(cost_matrix)
    assigned_student_by_face: dict[int, int] = {}
    for r, c in zip(row_ind, col_ind):
        if c < num_students and sim_matrix[r, c] >= threshold:
            assigned_student_by_face[int(r)] = int(c)

    results: List[FaceMatch] = []
    for idx, face in enumerate(detected_faces):
        student_idx = assigned_student_by_face.get(idx)
        if student_idx is None:
            best_sim = float(np.max(sim_matrix[idx])) if num_students > 0 else 0.0
            results.append(
                FaceMatch(
                    face_index=face.face_index,
                    bbox=face.bbox,
                    det_score=face.det_score,
                    roll_no=None,
                    name="unknown",
                    similarity=max(0.0, best_sim),
                    matched=False,
                    blur_score=face.blur_score,
                )
            )
        else:
            student = enrolled_students[student_idx]
            results.append(
                FaceMatch(
                    face_index=face.face_index,
                    bbox=face.bbox,
                    det_score=face.det_score,
                    roll_no=student.roll_no,
                    name=student.name,
                    similarity=float(sim_matrix[idx, student_idx]),
                    matched=True,
                    blur_score=face.blur_score,
                )
            )
    return results


def parse_kent_csv(csv_path: str | Path) -> List[KentStudentRecord]:
    """Read Kent attendance CSV containing at minimum roll_no and status columns."""
    path = Path(csv_path)
    records: List[KentStudentRecord] = []
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames:
            return records
        normalized_headers = {h.strip().lower(): h for h in reader.fieldnames if h}
        roll_key = normalized_headers.get("roll_no") or normalized_headers.get("roll")
        status_key = normalized_headers.get("status")
        name_key = normalized_headers.get("name")
        if not roll_key or not status_key:
            raise ValueError(
                f"Kent CSV {path} must contain 'roll_no' and 'status' columns; found {reader.fieldnames}"
            )

        for row in reader:
            roll_no = (row.get(roll_key) or "").strip()
            status = (row.get(status_key) or "").strip()
            if not roll_no:
                continue
            name = (row.get(name_key) or "").strip() if name_key else None
            is_present = status.lower() in PRESENT_STATUS_VALUES
            records.append(
                KentStudentRecord(
                    roll_no=roll_no,
                    status=status,
                    name=name or None,
                    is_present=is_present,
                )
            )
    return records


def compare_with_kent(
    face_matches: Iterable[FaceMatch],
    kent_records: Iterable[KentStudentRecord],
    enrolled_students: Optional[Sequence[EnrolledStudent]] = None,
) -> AttendanceComparison:
    """Compare recognized faces against Kent's present list."""
    matches = list(face_matches)
    present_map: dict[str, KentStudentRecord] = {}
    enrolled_names = {s.roll_no: s.name for s in (enrolled_students or [])}

    for rec in kent_records:
        if rec.is_present:
            resolved_name = rec.name or enrolled_names.get(rec.roll_no)
            present_map[rec.roll_no] = KentStudentRecord(
                roll_no=rec.roll_no,
                status=rec.status,
                name=resolved_name,
                is_present=True,
            )

    matched_by_roll: dict[str, FaceMatch] = {}
    unknown_faces: List[FaceMatch] = []
    for fm in matches:
        if fm.matched and fm.roll_no:
            matched_by_roll[fm.roll_no] = fm
        else:
            unknown_faces.append(fm)

    verified: List[FaceMatch] = []
    missed_scan: List[FaceMatch] = []
    for roll_no, fm in matched_by_roll.items():
        if roll_no in present_map:
            verified.append(fm)
        else:
            missed_scan.append(fm)

    suspected_proxy: List[KentStudentRecord] = [
        rec for roll_no, rec in present_map.items() if roll_no not in matched_by_roll
    ]

    return AttendanceComparison(
        verified=verified,
        suspected_proxy=suspected_proxy,
        missed_scan=missed_scan,
        unknown_faces=unknown_faces,
        kent_present_count=len(present_map),
        seen_in_class_count=len(matches),
        matched_student_count=len(matched_by_roll),
    )
