"""Multi-pass InsightFace / ArcFace face detection for flat-floor classrooms."""

from __future__ import annotations

from pathlib import Path
import threading
from typing import List, Optional, Tuple

import cv2
import numpy as np

from app.core.config import Settings, get_settings
from app.engine.matcher import DetectedFace, l2_normalize


class FaceEngineError(RuntimeError):
    """Raised when an image cannot be decoded or face engine initialization fails."""


def _bbox_iou_and_containment(
    a: Tuple[int, int, int, int], b: Tuple[int, int, int, int]
) -> Tuple[float, float]:
    ax1, ay1, ax2, ay2 = a
    bx1, by1, bx2, by2 = b
    ix1, iy1 = max(ax1, bx1), max(ay1, by1)
    ix2, iy2 = min(ax2, bx2), min(ay2, by2)
    inter = max(0, ix2 - ix1) * max(0, iy2 - iy1)
    if inter <= 0:
        return 0.0, 0.0
    area_a = max(1, (ax2 - ax1) * (ay2 - ay1))
    area_b = max(1, (bx2 - bx1) * (by2 - by1))
    union = area_a + area_b - inter
    iou = inter / max(1, union)
    containment = inter / min(area_a, area_b)
    return float(iou), float(containment)


def _compute_blur_score(bgr_img: np.ndarray, bbox: Tuple[int, int, int, int]) -> float:
    """Estimate sharpness via normalized variance of Laplacian on the face crop."""
    x1, y1, x2, y2 = bbox
    crop = bgr_img[y1:y2, x1:x2]
    if crop.size == 0:
        return 0.0
    # Normalize crop width to 96px so blur metric stays consistent across distance scales
    ch, cw = crop.shape[:2]
    if cw > 0 and ch > 0:
        target_h = max(24, int(round(ch * (96.0 / cw))))
        resized = cv2.resize(crop, (96, target_h), interpolation=cv2.INTER_LINEAR)
    else:
        resized = crop
    gray = cv2.cvtColor(resized, cv2.COLOR_BGR2GRAY)
    return float(cv2.Laplacian(gray, cv2.CV_64F).var())


def _apply_clahe_bgr(bgr_img: np.ndarray) -> np.ndarray:
    """Gentle LAB luminance contrast normalization for dimly lit classroom corners."""
    lab = cv2.cvtColor(bgr_img, cv2.COLOR_BGR2LAB)
    l_chan, a_chan, b_chan = cv2.split(lab)
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    l_enhanced = clahe.apply(l_chan)
    merged = cv2.merge((l_enhanced, a_chan, b_chan))
    return cv2.cvtColor(merged, cv2.COLOR_LAB2BGR)


class FaceEngine:
    """Thread-safe InsightFace wrapper with multi-scale tiled + CLAHE enhancement."""

    def __init__(self, settings: Optional[Settings] = None) -> None:
        self.settings = settings or get_settings()
        self._lock = threading.Lock()
        self._app = None
        self._current_det_size: Optional[Tuple[int, int]] = None

    def _ensure_loaded(self, det_size: Optional[Tuple[int, int]] = None) -> None:
        target_det_size = det_size or (
            self.settings.face_det_width,
            self.settings.face_det_height,
        )
        with self._lock:
            if self._app is None:
                from insightface.app import FaceAnalysis

                root_dir = self.settings.insightface_root_path
                root_dir.mkdir(parents=True, exist_ok=True)
                app = FaceAnalysis(
                    name=self.settings.insightface_model_pack,
                    root=str(root_dir),
                    providers=self.settings.providers_list,
                )
                app.prepare(
                    ctx_id=-1,
                    det_thresh=self.settings.face_det_thresh,
                    det_size=target_det_size,
                )
                self._app = app
                self._current_det_size = target_det_size
            elif self._current_det_size != target_det_size:
                self._app.prepare(
                    ctx_id=-1,
                    det_thresh=self.settings.face_det_thresh,
                    det_size=target_det_size,
                )
                self._current_det_size = target_det_size

    def _read_bgr_image(self, image_path: str | Path) -> Tuple[np.ndarray, int, int]:
        path = Path(image_path)
        if not path.exists():
            raise FaceEngineError(f"Image file not found: {path}")
        img = cv2.imread(str(path))
        if img is None:
            raise FaceEngineError(f"Unable to decode image file: {path}")
        height, width = img.shape[:2]
        return img, width, height

    def _run_raw(self, bgr_img: np.ndarray) -> list:
        with self._lock:
            return self._app.get(bgr_img)

    def _extract_candidates(
        self,
        raw_faces: list,
        offset_x: int,
        offset_y: int,
        full_img: np.ndarray,
        source_priority: float,
    ) -> List[Tuple[float, Tuple[int, int, int, int], float, np.ndarray, float]]:
        height, width = full_img.shape[:2]
        candidates = []
        for face in raw_faces:
            x1, y1, x2, y2 = [int(round(v)) for v in face.bbox[:4]]
            x1 = max(0, min(x1 + offset_x, width - 1))
            y1 = max(0, min(y1 + offset_y, height - 1))
            x2 = max(x1 + 1, min(x2 + offset_x, width))
            y2 = max(y1 + 1, min(y2 + offset_y, height))
            det_score = float(getattr(face, "det_score", 1.0))
            emb = l2_normalize(face.normed_embedding)
            blur = _compute_blur_score(full_img, (x1, y1, x2, y2))
            rank = det_score * source_priority
            candidates.append((rank, (x1, y1, x2, y2), det_score, emb, blur))
        return candidates

    def detect_faces(
        self,
        image_path: str | Path,
        det_size: Optional[Tuple[int, int]] = None,
        tiled: Optional[bool] = None,
    ) -> Tuple[List[DetectedFace], int, int]:
        """Detect every student face using full-frame, CLAHE, and 2x2 tiled passes."""
        img, width, height = self._read_bgr_image(image_path)
        self._ensure_loaded(det_size=det_size)

        # Pass 1: Full-frame high-res detection
        candidates = self._extract_candidates(
            self._run_raw(img), 0, 0, img, source_priority=1.05
        )

        # Pass 2: CLAHE luminance enhancement for backlit/dim flat-floor rows
        if self.settings.face_clahe_enhance:
            enhanced = _apply_clahe_bgr(img)
            candidates.extend(
                self._extract_candidates(
                    self._run_raw(enhanced), 0, 0, img, source_priority=0.92
                )
            )

        # Pass 3: Overlapping 2x2 tiles for small/distant back-table student faces
        use_tiled = self.settings.face_tiled_detection if tiled is None else tiled
        if use_tiled and width >= 900 and height >= 500:
            x_split = int(width * 0.6)
            x_start2 = int(width * 0.4)
            y_split = int(height * 0.62)
            y_start2 = int(height * 0.35)
            tiles = [
                (0, 0, x_split, y_split),
                (x_start2, 0, width, y_split),
                (0, y_start2, x_split, height),
                (x_start2, y_start2, width, height),
            ]
            for tx1, ty1, tx2, ty2 in tiles:
                crop = img[ty1:ty2, tx1:tx2]
                if crop.size == 0:
                    continue
                candidates.extend(
                    self._extract_candidates(
                        self._run_raw(crop), tx1, ty1, img, source_priority=1.0
                    )
                )

        # Non-maximum suppression across passes
        candidates.sort(key=lambda item: item[0], reverse=True)
        kept: List[Tuple[Tuple[int, int, int, int], float, np.ndarray, float]] = []
        for _rank, bbox, det_score, emb, blur in candidates:
            duplicate = False
            for k_bbox, _k_score, _k_emb, _k_blur in kept:
                iou, containment = _bbox_iou_and_containment(bbox, k_bbox)
                if iou >= 0.42 or containment >= 0.65:
                    duplicate = True
                    break
            if not duplicate:
                kept.append((bbox, det_score, emb, blur))

        kept.sort(key=lambda item: (item[0][1] // 40, item[0][0]))
        results: List[DetectedFace] = [
            DetectedFace(
                face_index=idx,
                bbox=bbox,
                det_score=det_score,
                embedding=emb,
                blur_score=blur,
            )
            for idx, (bbox, det_score, emb, blur) in enumerate(kept)
        ]
        return results, width, height

    def extract_primary_embedding(self, image_path: str | Path) -> np.ndarray:
        """Detect the main face in an enrollment portrait and return its embedding."""
        faces, _, _ = self.detect_faces(image_path, det_size=(640, 640), tiled=False)
        if not faces:
            faces, _, _ = self.detect_faces(image_path, tiled=False)
        if not faces:
            raise FaceEngineError(f"No face detected in enrollment image: {image_path}")

        best_face = max(
            faces,
            key=lambda f: (f.bbox[2] - f.bbox[0]) * (f.bbox[3] - f.bbox[1]) * max(f.det_score, 0.1),
        )
        return best_face.embedding


_engine_singleton: Optional[FaceEngine] = None
_engine_lock = threading.Lock()


def get_face_engine() -> FaceEngine:
    global _engine_singleton
    with _engine_lock:
        if _engine_singleton is None:
            _engine_singleton = FaceEngine()
        return _engine_singleton
