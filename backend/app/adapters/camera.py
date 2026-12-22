"""Classroom CCTV & IP camera capture adapters (RTSP, HTTP snapshot, Demo)."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import cv2
import httpx

from app.core.config import Settings, get_settings
from app.models.entities import ClassroomCamera


class CameraAdapterError(RuntimeError):
    """Raised when a classroom CCTV or snapshot camera cannot be reached."""


@dataclass(frozen=True)
class CameraTestResult:
    ok: bool
    status: str
    detail: str
    resolution: Optional[str] = None


class CameraAdapter(ABC):
    """Abstract classroom camera frame capture interface."""

    @abstractmethod
    def test_connection(self) -> CameraTestResult:
        """Check whether the camera stream or snapshot endpoint is reachable."""

    @abstractmethod
    def capture_frame(self) -> bytes:
        """Capture a single JPEG classroom frame."""


class DemoCameraAdapter(CameraAdapter):
    """Simulated flat-classroom CCTV feed for Demo Mode & integration testing."""

    def __init__(self, stream_url: str, settings: Optional[Settings] = None) -> None:
        self.stream_url = stream_url
        self.settings = settings or get_settings()

    def _resolve_sample_path(self) -> Path:
        class_dir = Path(self.settings.enroll_dir).parent / "class_photos"
        if "retake" in self.stream_url or "105" in self.stream_url:
            alt = class_dir / "classroom_retake_corner.jpg"
            if alt.exists():
                return alt
        primary = class_dir / "classroom_demo.jpg"
        if primary.exists():
            return primary
        raise CameraAdapterError(f"Demo classroom camera feed image not found in {class_dir}")

    def test_connection(self) -> CameraTestResult:
        path = self._resolve_sample_path()
        img = cv2.imread(str(path))
        if img is None:
            return CameraTestResult(ok=False, status="error", detail="Demo image unreadable")
        h, w = img.shape[:2]
        return CameraTestResult(
            ok=True,
            status="online",
            detail=f"Demo flat-classroom CCTV feed ready ({path.name})",
            resolution=f"{w}x{h}",
        )

    def capture_frame(self) -> bytes:
        return self._resolve_sample_path().read_bytes()


class HttpSnapshotCameraAdapter(CameraAdapter):
    """Fetches JPEG/PNG snapshots from ONVIF / IP camera HTTP endpoints."""

    def __init__(
        self,
        url: str,
        username: Optional[str] = None,
        password: Optional[str] = None,
        transport: Optional[httpx.BaseTransport] = None,
    ) -> None:
        self.url = url
        self.username = username
        self.password = password
        self.transport = transport

    def _client(self) -> httpx.Client:
        auth = (
            httpx.BasicAuth(self.username, self.password or "")
            if self.username
            else None
        )
        return httpx.Client(timeout=10, auth=auth, transport=self.transport, follow_redirects=True)

    def test_connection(self) -> CameraTestResult:
        try:
            frame = self.capture_frame()
            arr = cv2.imdecode(
                __import__("numpy").frombuffer(frame, dtype="uint8"),
                cv2.IMREAD_COLOR,
            )
            if arr is None:
                return CameraTestResult(ok=False, status="error", detail="Endpoint did not return a valid image")
            h, w = arr.shape[:2]
            return CameraTestResult(ok=True, status="online", detail="HTTP snapshot reachable", resolution=f"{w}x{h}")
        except CameraAdapterError as exc:
            return CameraTestResult(ok=False, status="error", detail=str(exc))

    def capture_frame(self) -> bytes:
        try:
            with self._client() as client:
                resp = client.get(self.url)
                resp.raise_for_status()
                if not resp.content:
                    raise CameraAdapterError("Empty snapshot response from IP camera")
                return resp.content
        except httpx.HTTPError as exc:
            raise CameraAdapterError(f"HTTP snapshot camera failed: {exc}") from exc


class RtspOpenCvCameraAdapter(CameraAdapter):
    """Captures a live frame from an RTSP CCTV stream or local device via OpenCV."""

    def __init__(self, stream_url: str) -> None:
        self.stream_url = stream_url

    def _open_capture(self):
        source = int(self.stream_url) if self.stream_url.isdigit() else self.stream_url
        cap = cv2.VideoCapture(source)
        if not cap or not cap.isOpened():
            if cap:
                cap.release()
            raise CameraAdapterError(f"Could not open camera stream: {self.stream_url}")
        return cap

    def test_connection(self) -> CameraTestResult:
        try:
            cap = self._open_capture()
            try:
                ok, frame = cap.read()
                if not ok or frame is None:
                    return CameraTestResult(ok=False, status="error", detail="Stream opened but returned no frame")
                h, w = frame.shape[:2]
                return CameraTestResult(ok=True, status="online", detail="RTSP/video stream active", resolution=f"{w}x{h}")
            finally:
                cap.release()
        except CameraAdapterError as exc:
            return CameraTestResult(ok=False, status="error", detail=str(exc))

    def capture_frame(self) -> bytes:
        cap = self._open_capture()
        try:
            # Flush 2 buffered frames so we capture the latest live classroom state
            ok, frame = False, None
            for _ in range(3):
                ok, frame = cap.read()
            if not ok or frame is None:
                raise CameraAdapterError("Failed to read frame from CCTV stream")
            success, encoded = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 92])
            if not success:
                raise CameraAdapterError("Failed to encode CCTV frame as JPEG")
            return bytes(encoded.tobytes())
        finally:
            cap.release()


def build_camera_adapter(
    camera: ClassroomCamera,
    settings: Optional[Settings] = None,
) -> CameraAdapter:
    cfg = settings or get_settings()
    url = camera.stream_url.strip()
    if url.startswith("demo://") or camera.camera_type == "demo_cctv":
        return DemoCameraAdapter(url, settings=cfg)
    if camera.camera_type == "http_snapshot" or url.startswith(("http://", "https://")):
        return HttpSnapshotCameraAdapter(url, username=camera.username)
    return RtspOpenCvCameraAdapter(url)
