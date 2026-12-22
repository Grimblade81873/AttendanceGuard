# AttendanceGuard — Newton Portal & CCTV Integration Guide

This document details what **Newton School of Technology (NST)** IT and academic teams configure to connect **AttendanceGuard** with Newton Portal, Kent attendance, OIDC SSO, and classroom CCTV feeds.

---

## 1. Newton Portal & Kent Access

Configure via `.env` or live inside **Newton Portal** (`/portal`):

1. **API Mode (`KENT_ADAPTER=api`)**
   - `KENT_API_BASE_URL`, `KENT_API_TOKEN`, and field-mapping file (`config/kent_field_mapping.example.json`).
   - `PORTAL_BASE_URL` and `PORTAL_API_TOKEN` for syncing timetables and pushing verified attendance back.
2. **CSV Mode (`KENT_ADAPTER=csv`)**
   - Drop session CSVs (`roll_no, status`) in `KENT_CSV_DIR` or upload alongside the classroom photo.

---

## 2. Classroom CCTV & Facial Recognition Cameras

Register room cameras under **Cameras and CCTV** (`/cameras`) or via `POST /api/v1/cameras`:
- **RTSP CCTV (`rtsp_cctv`)**: e.g., `rtsp://user:pass@10.20.x.x:554/stream1`
- **HTTP Snapshot (`http_snapshot`)**: ONVIF / IP camera JPEG endpoint
- **Live Browser Facial Camera**: WebRTC `getUserMedia` capture directly from podium laptops/tablets
- **Demo Feeds (`demo_cctv`)**: `demo://lh-302`, `demo://lh-105-retake` for end-to-end training & dry runs

### Flat-Floor Classroom Photo Guidelines
Because NST classrooms have uniform-height tables (not tiered stadium steps):
1. Mount CCTV cameras or hold podium cameras slightly above eye level angled slightly down.
2. Keep overhead lights bright and avoid shooting directly into windows.
3. Enable `FACE_TILED_DETECTION=true` and `FACE_CLAHE_ENHANCE=true` for back-row tables.
4. When AttendanceGuard flags a low-clarity zone, capture an angled retake for that zone and click **Upload retake for unclear area** (`merge=true`).

---

## 3. SSO, Embedding & Finalize Webhooks

- **OIDC SSO (`AUTH_PROVIDER=oidc`)**: set `OIDC_ISSUER_URL`, `OIDC_AUDIENCE`, `OIDC_JWKS_URL`, `OIDC_ROLE_CLAIM`.
- **Three Portal Embed Options**:
  1. Standalone linked portal app (themed with NST logo and `#0673F9` / `#16191D`).
  2. `<attendanceguard-upload session-id="...">` Web Component (`/attendanceguard-upload.js`).
  3. `/embed/session/<session_id>` iframe view (`ALLOWED_ORIGINS` & `ALLOWED_FRAME_ANCESTORS`).
- **Signed Finalize Webhook**: `POST` to `FINALIZE_WEBHOOK_URL` signed with `X-AttendanceGuard-Signature: sha256=<hmac>`.

---

## 4. Pilot Launch Checklist

- [ ] Enroll student face embeddings (supports multiple angles per `roll_no`: `<roll_no>_<name>__2.jpg`); confirm zero raw portraits are stored in DB.
- [ ] Run **Test portal connection** & **Sync Kent roster** on `/portal`.
- [ ] Register room CCTV feeds on `/cameras` and run connection test.
- [ ] Verify teacher isolation (`teacher`), read-only (`viewer`), and admin deletion (`DELETE /api/v1/students/{roll_no}`).
- [ ] Confirm expired class photos purge cleanly after `PHOTO_RETENTION_HOURS`.
