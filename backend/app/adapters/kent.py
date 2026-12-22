"""Kent attendance adapter interface with CSV and configurable API implementations."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any, Dict, List, Optional

import httpx

from app.core.config import Settings, get_settings
from app.engine.matcher import KentStudentRecord, PRESENT_STATUS_VALUES, parse_kent_csv


@dataclass(frozen=True)
class KentSessionDetails:
    """Metadata describing a scheduled class session from Kent."""

    session_id: str
    course_code: str
    course_name: str
    section: Optional[str] = None
    room: Optional[str] = None
    teacher_email: Optional[str] = None
    scheduled_at: Optional[datetime] = None


class KentAdapterError(RuntimeError):
    """Raised when Kent data cannot be retrieved or parsed."""


class KentAdapter(ABC):
    """Abstract interface for fetching attendance and session info from Kent."""

    @abstractmethod
    def get_present_students(self, session_id: str) -> List[KentStudentRecord]:
        """Return attendance records (especially students marked present) for a session."""

    @abstractmethod
    def get_session_details(self, session_id: str) -> KentSessionDetails:
        """Return course/room/schedule metadata for a session."""


class CsvKentAdapter(KentAdapter):
    """Reads Kent exports from local CSV files inside KENT_CSV_DIR."""

    def __init__(self, csv_dir: str | Path) -> None:
        self.csv_dir = Path(csv_dir)

    def _resolve_csv_path(self, session_id: str) -> Path:
        candidates = [
            self.csv_dir / f"{session_id}.csv",
            self.csv_dir / f"{session_id.lower()}.csv",
            self.csv_dir / "default.csv",
        ]
        for candidate in candidates:
            if candidate.exists():
                return candidate
        raise KentAdapterError(
            f"No Kent CSV found for session '{session_id}' inside {self.csv_dir}"
        )

    def get_present_students(self, session_id: str) -> List[KentStudentRecord]:
        csv_path = self._resolve_csv_path(session_id)
        records = parse_kent_csv(csv_path)
        return [r for r in records if r.is_present]

    def get_session_details(self, session_id: str) -> KentSessionDetails:
        meta_path = self.csv_dir / "sessions.json"
        if meta_path.exists():
            data = json.loads(meta_path.read_text(encoding="utf-8"))
            if session_id in data:
                entry = data[session_id]
                scheduled_raw = entry.get("scheduled_at")
                scheduled_dt = (
                    datetime.fromisoformat(scheduled_raw)
                    if scheduled_raw
                    else datetime.now(timezone.utc)
                )
                return KentSessionDetails(
                    session_id=session_id,
                    course_code=entry.get("course_code", "CS-GEN"),
                    course_name=entry.get("course_name", session_id),
                    section=entry.get("section"),
                    room=entry.get("room"),
                    teacher_email=entry.get("teacher_email"),
                    scheduled_at=scheduled_dt,
                )
        return KentSessionDetails(
            session_id=session_id,
            course_code=session_id.split("-")[0] if "-" in session_id else "COURSE",
            course_name=f"Session {session_id}",
            scheduled_at=datetime.now(timezone.utc),
        )


def _extract_dotted(payload: Any, dotted_path: str, default: Any = None) -> Any:
    if not dotted_path:
        return payload
    current = payload
    for key in dotted_path.split("."):
        if isinstance(current, dict) and key in current:
            current = current[key]
        else:
            return default
    return current


class ApiKentAdapter(KentAdapter):
    """HTTP API adapter configured via env vars and a JSON field-mapping file."""

    def __init__(
        self,
        base_url: str,
        api_token: str,
        mapping_file: str | Path,
        timeout_seconds: int = 15,
        transport: Optional[httpx.BaseTransport] = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_token = api_token
        self.timeout_seconds = timeout_seconds
        self.transport = transport
        mapping_path = Path(mapping_file)
        if not mapping_path.exists():
            raise KentAdapterError(f"Kent field mapping file not found: {mapping_path}")
        self.mapping: Dict[str, Any] = json.loads(mapping_path.read_text(encoding="utf-8"))

    def _client(self) -> httpx.Client:
        if not self.base_url:
            raise KentAdapterError(
                "KENT_API_BASE_URL is not configured; set it in .env or use KENT_ADAPTER=csv."
            )
        headers = {"Accept": "application/json"}
        if self.api_token:
            headers["Authorization"] = f"Bearer {self.api_token}"
        return httpx.Client(
            base_url=self.base_url,
            headers=headers,
            timeout=self.timeout_seconds,
            transport=self.transport,
        )

    def get_present_students(self, session_id: str) -> List[KentStudentRecord]:
        template = self.mapping.get(
            "attendance_endpoint_template",
            "/api/sessions/{session_id}/attendance",
        )
        endpoint = template.format(session_id=session_id)
        try:
            with self._client() as client:
                response = client.get(endpoint)
                response.raise_for_status()
                payload = response.json()
        except httpx.HTTPError as exc:
            raise KentAdapterError(f"Kent API request failed ({endpoint}): {exc}") from exc

        records_path = self.mapping.get("records_path", "data.students")
        raw_records = _extract_dotted(payload, records_path, default=[])
        if not isinstance(raw_records, list):
            raise KentAdapterError(f"Expected list at '{records_path}' in Kent API response")

        field_map = self.mapping.get("fields", {})
        roll_key = field_map.get("roll_no", "roll_no")
        name_key = field_map.get("name", "name")
        status_key = field_map.get("status", "status")
        present_values = {
            str(v).strip().lower()
            for v in self.mapping.get("present_values", list(PRESENT_STATUS_VALUES))
        }

        results: List[KentStudentRecord] = []
        for item in raw_records:
            if not isinstance(item, dict):
                continue
            roll_no = str(item.get(roll_key, "")).strip()
            status = str(item.get(status_key, "")).strip()
            name = str(item.get(name_key, "")).strip() or None
            if not roll_no:
                continue
            is_present = status.lower() in present_values
            if is_present:
                results.append(
                    KentStudentRecord(
                        roll_no=roll_no,
                        status=status,
                        name=name,
                        is_present=True,
                    )
                )
        return results

    def get_session_details(self, session_id: str) -> KentSessionDetails:
        template = self.mapping.get("session_endpoint_template", "/api/sessions/{session_id}")
        endpoint = template.format(session_id=session_id)
        try:
            with self._client() as client:
                response = client.get(endpoint)
                response.raise_for_status()
                payload = response.json()
        except httpx.HTTPError as exc:
            raise KentAdapterError(f"Kent API session lookup failed ({endpoint}): {exc}") from exc

        smap = self.mapping.get("session_fields", {})
        scheduled_raw = _extract_dotted(payload, smap.get("scheduled_at", "scheduled_at"))
        scheduled_dt = None
        if isinstance(scheduled_raw, str) and scheduled_raw:
            scheduled_dt = datetime.fromisoformat(scheduled_raw.replace("Z", "+00:00"))

        return KentSessionDetails(
            session_id=str(_extract_dotted(payload, smap.get("session_id", "id"), session_id)),
            course_code=str(_extract_dotted(payload, smap.get("course_code", "course_code"), "COURSE")),
            course_name=str(_extract_dotted(payload, smap.get("course_name", "course_name"), session_id)),
            section=_extract_dotted(payload, smap.get("section", "section")),
            room=_extract_dotted(payload, smap.get("room", "room")),
            teacher_email=_extract_dotted(payload, smap.get("teacher_email", "teacher_email")),
            scheduled_at=scheduled_dt or datetime.now(timezone.utc),
        )


def build_kent_adapter(settings: Optional[Settings] = None) -> KentAdapter:
    cfg = settings or get_settings()
    if cfg.kent_adapter.lower() == "api":
        return ApiKentAdapter(
            base_url=cfg.kent_api_base_url,
            api_token=cfg.kent_api_token,
            mapping_file=cfg.kent_field_mapping_file,
            timeout_seconds=cfg.kent_api_timeout_seconds,
        )
    return CsvKentAdapter(csv_dir=cfg.kent_csv_dir)
