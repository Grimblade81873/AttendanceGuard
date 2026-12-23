# AttendanceGuard

Classroom attendance verification, CCTV recognition, and Newton Portal connector built for **Newton School of Technology**.

- **Live Web App (Vercel):** https://attendanceguard-gamma.vercel.app
- **Backend API (Railway):** https://attendanceguard-api-production.up.railway.app (Docs: https://attendanceguard-api-production.up.railway.app/docs)

Students occasionally check in on Kent's facial-recognition kiosk and leave before class begins. **AttendanceGuard** lets a teacher upload a classroom photo, capture a snapshot from room CCTV, or use a live facial recognition camera, detects faces locally using multi-scale **InsightFace / ArcFace** embeddings, highlights any unclear flat-floor seating zones for targeted retake, and lets the teacher make every final decision.

> **Human-in-the-loop guarantee:** AttendanceGuard never marks any student absent automatically.

---

## Key Capabilities

- **Multi-Scale & Tiled Classroom Recognition:** Full-frame `1280×1280` RetinaFace detection combined with overlapping `2×2` tiles and CLAHE luminance enhancement to read smaller and shadowed back-table student faces in flat-floor rooms.
- **Scan Quality & Retake Zone Guidance:** Reports total faces scanned, clearly readable faces vs. low-clarity faces, highlights specific flat-room zones needing a retake (e.g., *Back-right area*), and supports **Merge Retake** uploads so earlier matches stay verified.
- **Flat-Floor Photo Guidance:** Built-in instructions tailored for level-table classrooms (elevate slightly above eye level, shoot from center aisle or front-left/front-right, lower laptops briefly).
- **CCTV & Live Facial Camera System:** Register RTSP/ONVIF/HTTP IP cameras or Demo room feeds (`/cameras`), test stream health, capture directly into any session, or use the browser WebRTC live facial camera kiosk.
- **Newton Portal Connector:** Configure portal endpoints, test connection diagnostics, sync Kent rosters, embed `<attendanceguard-upload>` or `/embed/session/:id` iframes, and push HMAC-SHA256 signed attendance back to Newton Portal (`/portal`).
- **Privacy by Design:** Stores student embeddings only (`student_embeddings`), never raw enrolled student photos. Class photos expire automatically after `PHOTO_RETENTION_HOURS`.

---

## Quick Start

```bash
cp .env.example .env
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
alembic upgrade head
```

### Stage 1 CLI Usage
```bash
PYTHONPATH=backend python -m app.cli.enroll --enroll-dir sample_data/enroll
PYTHONPATH=backend python -m app.cli.verify \
  --photo sample_data/class_photos/classroom_demo.jpg \
  --kent-csv sample_data/kent/CS201-TODAY-0900.csv \
  --output data/annotated/demo_annotated.jpg
```

### Run Web App & API
```bash
cd frontend && npm install && npm run build && cd ..
PYTHONPATH=backend uvicorn app.main:app --host 127.0.0.1 --port 8000
```
Open `http://127.0.0.1:8000` (API OpenAPI docs at `http://127.0.0.1:8000/docs`).

---

## Demo Mode Accounts

| Role | Email | Password | Access Scope |
| :--- | :--- | :--- | :--- |
| Teacher | `ananya.mehta@nst.edu` | `Password123!` | Own sessions (`CS201`, `AI202`), CCTV capture, Newton Portal sync |
| Teacher | `vikram.rao@nst.edu` | `Password123!` | Own sessions (`CS205`) |
| Admin | `admin@nst.edu` | `Admin123!` | All sessions, settings, student deletion, retention purge |
| Viewer | `dean.viewer@nst.edu` | `Viewer123!` | Read-only sessions, reports, and exports |

---

## Running Tests

```bash
.venv/bin/pytest -v
```
