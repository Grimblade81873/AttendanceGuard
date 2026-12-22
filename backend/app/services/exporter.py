"""Attendance export generators: CSV, importable JSON, and PDF reports."""

from __future__ import annotations

import csv
from datetime import datetime, timezone
import io
import json
from typing import Any, Dict, List

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.models.entities import ClassSession, SessionStudentRecord


def build_final_attendance_payload(
    session: ClassSession,
    records: List[SessionStudentRecord],
) -> Dict[str, Any]:
    """Build importable JSON payload for college portal / webhook delivery."""
    exported_records = []
    for rec in sorted(records, key=lambda r: r.roll_no):
        if rec.decision == "rejected":
            final_status = "absent"
        elif rec.decision in {"approved", "auto_verified"}:
            final_status = "present"
        elif rec.category == "verified":
            final_status = "present"
        else:
            final_status = "needs_review"

        exported_records.append(
            {
                "roll_no": rec.roll_no,
                "student_name": rec.student_name,
                "kent_status": rec.kent_status,
                "seen_in_photo": rec.seen_in_photo,
                "confidence": round(rec.confidence, 4) if rec.confidence is not None else None,
                "category": rec.category,
                "teacher_decision": rec.decision,
                "decision_note": rec.decision_note,
                "final_status": final_status,
                "decided_at": rec.decided_at.isoformat() if rec.decided_at else None,
            }
        )

    return {
        "schema_version": "attendanceguard.attendance.v1",
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "session": {
            "id": session.id,
            "course_code": session.course_code,
            "course_name": session.course_name,
            "section": session.section,
            "room": session.room,
            "scheduled_at": session.scheduled_at.isoformat(),
            "status": session.status,
            "finalized_at": session.finalized_at.isoformat() if session.finalized_at else None,
            "kent_present_count": session.kent_present_count,
            "seen_in_class_count": session.seen_in_class_count,
            "flagged_count": session.flagged_count,
            "missed_scan_count": session.missed_scan_count,
        },
        "attendance": exported_records,
    }


def export_session_csv(session: ClassSession, records: List[SessionStudentRecord]) -> str:
    payload = build_final_attendance_payload(session, records)
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(
        [
            "session_id",
            "course_code",
            "roll_no",
            "student_name",
            "kent_status",
            "seen_in_photo",
            "confidence",
            "category",
            "teacher_decision",
            "final_status",
            "decision_note",
        ]
    )
    for item in payload["attendance"]:
        writer.writerow(
            [
                session.id,
                session.course_code,
                item["roll_no"],
                item["student_name"],
                item["kent_status"],
                "yes" if item["seen_in_photo"] else "no",
                "" if item["confidence"] is None else f"{item['confidence']:.3f}",
                item["category"],
                item["teacher_decision"],
                item["final_status"],
                item["decision_note"] or "",
            ]
        )
    return output.getvalue()


def export_history_csv(sessions: List[ClassSession]) -> str:
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(
        [
            "session_id",
            "course_code",
            "course_name",
            "section",
            "room",
            "scheduled_at",
            "status",
            "kent_present_count",
            "seen_in_class_count",
            "flagged_count",
            "missed_scan_count",
            "finalized_at",
        ]
    )
    for s in sessions:
        writer.writerow(
            [
                s.id,
                s.course_code,
                s.course_name,
                s.section or "",
                s.room or "",
                s.scheduled_at.isoformat(),
                s.status,
                s.kent_present_count,
                s.seen_in_class_count,
                s.flagged_count,
                s.missed_scan_count,
                s.finalized_at.isoformat() if s.finalized_at else "",
            ]
        )
    return output.getvalue()


def export_history_pdf(sessions: List[ClassSession], institution_name: str) -> bytes:
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, title="AttendanceGuard Attendance Report")
    styles = getSampleStyleSheet()
    elements = [
        Paragraph(f"{institution_name} — AttendanceGuard Report", styles["Title"]),
        Paragraph(
            f"Generated {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')} · {len(sessions)} session(s)",
            styles["Normal"],
        ),
        Spacer(1, 14),
    ]

    table_data = [["Session", "Course", "Scheduled", "Kent", "Seen", "Flagged", "Status"]]
    for s in sessions:
        table_data.append(
            [
                s.id,
                f"{s.course_code} ({s.section or '-'})",
                s.scheduled_at.strftime("%Y-%m-%d %H:%M"),
                str(s.kent_present_count),
                str(s.seen_in_class_count),
                str(s.flagged_count),
                s.status.replace("_", " ").title(),
            ]
        )

    table = Table(table_data, repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#16191D")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#F6F7F9")),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F6F7F9")]),
                ("PADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    elements.append(table)
    doc.build(elements)
    return buffer.getvalue()


def export_session_json(session: ClassSession, records: List[SessionStudentRecord]) -> str:
    return json.dumps(build_final_attendance_payload(session, records), indent=2)
