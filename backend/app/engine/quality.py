"""Scan readability diagnostics and flat-classroom retake zone guidance."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Sequence

from app.core.config import Settings, get_settings
from app.engine.matcher import FaceMatch


FLAT_CLASSROOM_PHOTO_TIPS: List[str] = [
    "Hold the camera slightly above eye level from the front podium so front-row heads do not hide back tables on a flat floor.",
    "Stand near the center aisle (or capture front-left and front-right angles for wide rooms).",
    "Ask students at back tables to look up briefly and keep laptop screens lowered for 2 seconds.",
    "Turn on overhead lights and avoid shooting directly into bright classroom windows.",
]


@dataclass(frozen=True)
class RetakeZone:
    zone_id: str
    label: str
    bbox_norm: List[float]  # [x1, y1, x2, y2] in 0..1
    affected_faces: int
    reason: str
    instruction: str


@dataclass
class ScanQualityReport:
    faces_detected: int
    readable_faces: int
    low_clarity_faces: int
    matched_faces: int
    unmatched_unknown_faces: int
    readability_percent: int
    retake_recommended: bool
    guidance_message: str
    retake_zones: List[RetakeZone] = field(default_factory=list)
    flat_room_tips: List[str] = field(default_factory=lambda: list(FLAT_CLASSROOM_PHOTO_TIPS))

    def to_dict(self) -> Dict[str, object]:
        return {
            "faces_detected": self.faces_detected,
            "readable_faces": self.readable_faces,
            "low_clarity_faces": self.low_clarity_faces,
            "matched_faces": self.matched_faces,
            "unmatched_unknown_faces": self.unmatched_unknown_faces,
            "readability_percent": self.readability_percent,
            "retake_recommended": self.retake_recommended,
            "guidance_message": self.guidance_message,
            "retake_zones": [
                {
                    "zone_id": z.zone_id,
                    "label": z.label,
                    "bbox_norm": z.bbox_norm,
                    "affected_faces": z.affected_faces,
                    "reason": z.reason,
                    "instruction": z.instruction,
                }
                for z in self.retake_zones
            ],
            "flat_room_tips": self.flat_room_tips,
        }


def _zone_for_center(cx: float, cy: float) -> tuple[str, str, List[float]]:
    row = "Back" if cy < 0.56 else ("Middle" if cy < 0.70 else "Front")
    col = "left" if cx < 0.36 else ("right" if cx > 0.64 else "center")
    zone_id = f"{row.lower()}-{col}"
    label = f"{row}-{col} area"

    x1 = 0.02 if col == "left" else (0.33 if col == "center" else 0.62)
    x2 = 0.38 if col == "left" else (0.67 if col == "center" else 0.98)
    y1 = 0.28 if row == "Back" else (0.48 if row == "Middle" else 0.60)
    y2 = 0.62 if row == "Back" else (0.76 if row == "Middle" else 0.94)
    return zone_id, label, [x1, y1, x2, y2]


def analyze_scan_quality(
    face_matches: Sequence[FaceMatch],
    image_width: int,
    image_height: int,
    kent_present_count: int,
    verified_count: int | None = None,
    settings: Settings | None = None,
) -> ScanQualityReport:
    """Evaluate how many scanned faces are clearly readable and highlight retake areas."""
    cfg = settings or get_settings()
    faces_detected = len(face_matches)

    if faces_detected == 0:
        return ScanQualityReport(
            faces_detected=0,
            readable_faces=0,
            low_clarity_faces=0,
            matched_faces=0,
            unmatched_unknown_faces=0,
            readability_percent=0,
            retake_recommended=True,
            guidance_message="No faces found. Try a brighter photo taken from the front of the class.",
            retake_zones=[
                RetakeZone(
                    zone_id="full-room",
                    label="Full classroom frame",
                    bbox_norm=[0.08, 0.25, 0.92, 0.88],
                    affected_faces=0,
                    reason="No faces were readable in the uploaded frame.",
                    instruction="Step to the front podium, raise the camera slightly above eye level, and capture again under bright lighting.",
                )
            ],
        )

    readable_faces = 0
    low_clarity_faces = 0
    matched_faces = 0
    unmatched_unknown = 0

    zone_issues: Dict[str, Dict[str, object]] = {}
    safe_w = max(1, image_width)
    safe_h = max(1, image_height)

    for fm in face_matches:
        x1, y1, x2, y2 = fm.bbox
        bw = max(1, x2 - x1)
        bh = max(1, y2 - y1)
        min_dim = min(bw, bh)
        cx = ((x1 + x2) / 2.0) / safe_w
        cy = ((y1 + y2) / 2.0) / safe_h

        if fm.matched:
            matched_faces += 1
        else:
            unmatched_unknown += 1

        is_small = min_dim < cfg.face_min_pixel_size
        is_blurry = fm.blur_score < 32.0
        is_low_det = fm.det_score < cfg.face_min_clarity_score

        if is_small or is_blurry or is_low_det:
            low_clarity_faces += 1
            reasons = []
            if is_small:
                reasons.append("face too far/small")
            if is_blurry:
                reasons.append("motion blur or soft focus")
            if is_low_det:
                reasons.append("partial occlusion or shadow")
            zone_id, label, norm_box = _zone_for_center(cx, cy)
            entry = zone_issues.setdefault(
                zone_id,
                {
                    "label": label,
                    "bbox_norm": norm_box,
                    "count": 0,
                    "reasons": set(),
                },
            )
            entry["count"] = int(entry["count"]) + 1
            entry["reasons"].update(reasons)  # type: ignore[attr-defined]
        else:
            readable_faces += 1

    retake_zones: List[RetakeZone] = []
    for zone_id, info in zone_issues.items():
        reasons_text = ", ".join(sorted(info["reasons"]))  # type: ignore[arg-type]
        label = str(info["label"])
        retake_zones.append(
            RetakeZone(
                zone_id=zone_id,
                label=label,
                bbox_norm=list(info["bbox_norm"]),  # type: ignore[arg-type]
                affected_faces=int(info["count"]),
                reason=reasons_text.capitalize(),
                instruction=f"Move 1–2 rows closer or angle the camera slightly higher toward the {label}, then upload a retake photo to merge.",
            )
        )

    # Flat-floor occlusion hint when Kent shows more students than spotted in the classroom photo
    kent_verified = matched_faces if verified_count is None else verified_count
    missing_from_photo = max(0, kent_present_count - kent_verified)
    if missing_from_photo > 0 and not retake_zones:
        retake_zones.append(
            RetakeZone(
                zone_id="back-tables",
                label="Back tables (flat-floor row)",
                bbox_norm=[0.18, 0.42, 0.82, 0.62],
                affected_faces=missing_from_photo,
                reason=f"{missing_from_photo} student(s) on Kent not visible in this angle",
                instruction="Because tables are at the same floor height, students in back rows may be hidden behind front neighbors. Capture an angled retake from the side aisle and merge.",
            )
        )

    readability_percent = round((readable_faces / faces_detected) * 100)
    retake_recommended = low_clarity_faces > 0 or missing_from_photo > 0

    if low_clarity_faces > 0:
        zone_names = ", ".join(z.label for z in retake_zones)
        guidance = (
            f"Scanned {faces_detected} face(s): {readable_faces} clearly readable, "
            f"{low_clarity_faces} low clarity. Retake advised for {zone_names}."
        )
    elif missing_from_photo > 0:
        guidance = (
            f"Scanned {faces_detected} face(s) ({readable_faces}/{faces_detected} clearly readable). "
            f"{missing_from_photo} Kent-present student(s) were not seen—upload an angled retake if anyone sat behind front tables."
        )
    else:
        guidance = (
            f"Scanned {faces_detected} face(s): {readable_faces}/{faces_detected} clearly readable. "
            "Every visible student face was read cleanly."
        )

    return ScanQualityReport(
        faces_detected=faces_detected,
        readable_faces=readable_faces,
        low_clarity_faces=low_clarity_faces,
        matched_faces=matched_faces,
        unmatched_unknown_faces=unmatched_unknown,
        readability_percent=readability_percent,
        retake_recommended=retake_recommended,
        guidance_message=guidance,
        retake_zones=retake_zones,
    )
