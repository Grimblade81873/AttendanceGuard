import React, { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  Activity,
  Camera,
  Cctv,
  CheckCircle2,
  Eye,
  Plus,
  ScanFace,
  Trash2,
  X,
} from "lucide-react";
import { api } from "../api/client";
import { LiveFaceCameraModal } from "../components/LiveFaceCameraModal";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";
import type { ClassroomCamera, SessionSummary } from "../types/api";

export const CamerasPage: React.FC = () => {
  const { user } = useAuth();
  const { pushToast } = useToast();
  const navigate = useNavigate();

  const [cameras, setCameras] = useState<ClassroomCamera[]>([]);
  const [sessions, setSessions] = useState<SessionSummary[]>([]);
  const [selectedSessionId, setSelectedSessionId] = useState("");
  const [loading, setLoading] = useState(true);
  const [previewCam, setPreviewCam] = useState<ClassroomCamera | null>(null);
  const [liveCamOpen, setLiveCamOpen] = useState(false);

  const [name, setName] = useState("");
  const [room, setRoom] = useState("");
  const [cameraType, setCameraType] = useState("rtsp_cctv");
  const [streamUrl, setStreamUrl] = useState("");
  const [saving, setSaving] = useState(false);

  const loadAll = useCallback(async () => {
    setLoading(true);
    try {
      const [cams, sess] = await Promise.all([api.listCameras(), api.listSessions()]);
      setCameras(cams);
      setSessions(sess);
      if (sess[0]) setSelectedSessionId(sess[0].id);
    } catch (err) {
      pushToast({
        message: err instanceof Error ? err.message : "Failed to load cameras",
        tone: "warning",
      });
    } finally {
      setLoading(false);
    }
  }, [pushToast]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const canWrite = user?.role !== "viewer";

  const handleRegister = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!name.trim() || !room.trim() || !streamUrl.trim()) return;
    setSaving(true);
    try {
      const created = await api.createCamera({
        name: name.trim(),
        room: room.trim(),
        camera_type: cameraType,
        stream_url: streamUrl.trim(),
      });
      setCameras((prev) => [...prev, created]);
      setName("");
      setRoom("");
      setStreamUrl("");
      pushToast({ message: `Registered camera ${created.name}.`, tone: "success" });
    } catch (err) {
      pushToast({
        message: err instanceof Error ? err.message : "Could not add camera",
        tone: "warning",
      });
    } finally {
      setSaving(false);
    }
  };

  const handleTest = async (cam: ClassroomCamera) => {
    try {
      const res = await api.testCamera(cam.id);
      pushToast({
        message: `${cam.name}: ${res.detail}${res.resolution ? ` (${res.resolution})` : ""}`,
        tone: res.ok ? "success" : "warning",
      });
      await loadAll();
    } catch (err) {
      pushToast({
        message: err instanceof Error ? err.message : "Camera test failed",
        tone: "warning",
      });
    }
  };

  const handleCaptureToSession = async (cam: ClassroomCamera) => {
    if (!selectedSessionId) return;
    try {
      await api.captureCctvForSession(cam.id, selectedSessionId);
      pushToast({
        message: `Captured frame from ${cam.name}. Opening session review.`,
        tone: "success",
      });
      navigate(`/sessions/${selectedSessionId}?scan=1`);
    } catch (err) {
      pushToast({
        message: err instanceof Error ? err.message : "CCTV capture failed",
        tone: "warning",
      });
    }
  };

  const handleLiveCapture = async (file: File) => {
    if (!selectedSessionId) return;
    await api.uploadClassPhoto(selectedSessionId, file);
    pushToast({ message: "Live camera frame scanned. Opening session review.", tone: "success" });
    navigate(`/sessions/${selectedSessionId}?scan=1`);
  };

  return (
    <div>
      <div className="pg-hero-strip" style={{ marginBottom: 22 }}>
        <div>
          <h1 style={{ fontSize: "clamp(1.4rem, 2.3vw, 1.85rem)", marginBottom: 4 }}>
            Cameras and CCTV integration
          </h1>
          <p style={{ margin: 0, color: "var(--pg-ink-muted)", fontSize: "0.93rem" }}>
            Connect classroom RTSP/ONVIF CCTV cameras or open the live facial recognition camera
            for flat-floor classrooms.
          </p>
        </div>

        <div style={{ display: "flex", gap: 10, flexWrap: "wrap", alignItems: "center" }}>
          <select
            className="pg-select"
            style={{ width: "auto" }}
            value={selectedSessionId}
            onChange={(e) => setSelectedSessionId(e.target.value)}
            aria-label="Target class session for camera capture"
          >
            {sessions.map((s) => (
              <option key={s.id} value={s.id}>
                Target: {s.course_code} ({s.id})
              </option>
            ))}
          </select>
          {canWrite && (
            <button
              type="button"
              className="pg-btn pg-btn-primary"
              onClick={() => setLiveCamOpen(true)}
              disabled={!selectedSessionId}
            >
              <ScanFace size={17} aria-hidden="true" />
              <span>Open live facial camera</span>
            </button>
          )}
        </div>
      </div>

      <div className="pg-grid-dash">
        {/* Registered cameras */}
        <section className="pg-ledger">
          <div className="pg-ledger-header">
            <div>
              <h2 style={{ fontSize: "1.12rem" }}>Classroom CCTV cameras ({cameras.length})</h2>
              <span style={{ fontSize: "0.84rem", color: "var(--pg-ink-muted)" }}>
                Test stream health, preview frame, or capture straight into a session
              </span>
            </div>
          </div>

          {loading ? (
            <div style={{ padding: 20, display: "grid", gap: 12 }}>
              <div className="pg-skeleton" style={{ height: 70 }} />
              <div className="pg-skeleton" style={{ height: 70 }} />
            </div>
          ) : (
            <div>
              {cameras.map((cam) => (
                <div key={cam.id} className="pg-session-row">
                  <div>
                    <div style={{ display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
                      <strong className="font-heading" style={{ fontSize: "1.02rem" }}>
                        {cam.name}
                      </strong>
                      <span
                        className={`pg-pill ${
                          cam.last_status === "online"
                            ? "pg-pill-teal"
                            : cam.last_status === "error"
                            ? "pg-pill-coral"
                            : "pg-pill-neutral"
                        }`}
                      >
                        <CheckCircle2 size={13} aria-hidden="true" />
                        <span>{cam.last_status}</span>
                      </span>
                    </div>
                    <div style={{ fontSize: "0.84rem", color: "var(--pg-ink-muted)", marginTop: 4 }}>
                      Room {cam.room} · Type: {cam.camera_type} · Source: <code>{cam.stream_url}</code>
                    </div>
                  </div>
                  <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                    <button
                      type="button"
                      className="pg-btn pg-btn-outline pg-btn-sm"
                      onClick={() => handleTest(cam)}
                    >
                      <Activity size={14} aria-hidden="true" />
                      <span>Test</span>
                    </button>
                    <button
                      type="button"
                      className="pg-btn pg-btn-outline pg-btn-sm"
                      onClick={() => setPreviewCam(cam)}
                    >
                      <Eye size={14} aria-hidden="true" />
                      <span>Preview</span>
                    </button>
                    {canWrite && (
                      <button
                        type="button"
                        className="pg-btn pg-btn-primary pg-btn-sm"
                        disabled={!selectedSessionId}
                        onClick={() => handleCaptureToSession(cam)}
                      >
                        <Camera size={14} aria-hidden="true" />
                        <span>Capture &amp; scan</span>
                      </button>
                    )}
                    {canWrite && (
                      <button
                        type="button"
                        className="pg-btn pg-btn-ghost pg-btn-sm"
                        aria-label={`Remove ${cam.name}`}
                        onClick={async () => {
                          await api.deleteCamera(cam.id);
                          setCameras((prev) => prev.filter((c) => c.id !== cam.id));
                        }}
                      >
                        <Trash2 size={14} />
                      </button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>

        {/* Register new CCTV camera */}
        {canWrite && (
          <section className="pg-panel" style={{ padding: 22 }}>
            <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 12 }}>
              <Cctv size={19} color="var(--pg-primary)" aria-hidden="true" />
              <h2 style={{ fontSize: "1.12rem" }}>Add classroom CCTV stream</h2>
            </div>
            <form onSubmit={handleRegister} style={{ display: "grid", gap: 12 }}>
              <div>
                <label htmlFor="cam-name" style={{ display: "block", fontWeight: 600, fontSize: "0.86rem", marginBottom: 4 }}>
                  Camera label
                </label>
                <input
                  id="cam-name"
                  className="pg-input"
                  placeholder="e.g. LH-305 Front Ceiling CCTV"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  required
                />
              </div>

              <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(140px, 1fr))", gap: 10 }}>
                <div>
                  <label htmlFor="cam-room" style={{ display: "block", fontWeight: 600, fontSize: "0.86rem", marginBottom: 4 }}>
                    Room code
                  </label>
                  <input
                    id="cam-room"
                    className="pg-input"
                    placeholder="LH-305"
                    value={room}
                    onChange={(e) => setRoom(e.target.value)}
                    required
                  />
                </div>
                <div>
                  <label htmlFor="cam-type" style={{ display: "block", fontWeight: 600, fontSize: "0.86rem", marginBottom: 4 }}>
                    Stream type
                  </label>
                  <select
                    id="cam-type"
                    className="pg-select"
                    value={cameraType}
                    onChange={(e) => setCameraType(e.target.value)}
                  >
                    <option value="rtsp_cctv">RTSP CCTV</option>
                    <option value="http_snapshot">HTTP Snapshot</option>
                    <option value="demo_cctv">Demo Classroom Feed</option>
                    <option value="webcam_kiosk">USB / Kiosk Cam</option>
                  </select>
                </div>
              </div>

              <div>
                <label htmlFor="cam-url" style={{ display: "block", fontWeight: 600, fontSize: "0.86rem", marginBottom: 4 }}>
                  RTSP / Snapshot URL
                </label>
                <input
                  id="cam-url"
                  className="pg-input"
                  placeholder="rtsp://10.20.1.50:554/stream1 or demo://lh-302"
                  value={streamUrl}
                  onChange={(e) => setStreamUrl(e.target.value)}
                  required
                />
              </div>

              <button type="submit" className="pg-btn pg-btn-primary" disabled={saving}>
                <Plus size={16} aria-hidden="true" />
                <span>{saving ? "Saving..." : "Register CCTV camera"}</span>
              </button>
            </form>
          </section>
        )}
      </div>

      {/* Snapshot preview modal */}
      {previewCam && (
        <div className="pg-modal-backdrop" role="dialog" aria-modal="true">
          <div className="pg-modal" style={{ maxWidth: 680 }}>
            <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 12 }}>
              <h2 style={{ fontSize: "1.18rem" }}>{previewCam.name} — Live snapshot</h2>
              <button
                type="button"
                className="pg-btn pg-btn-ghost pg-btn-sm"
                onClick={() => setPreviewCam(null)}
                aria-label="Close preview"
              >
                <X size={18} />
              </button>
            </div>
            <img
              src={api.cameraSnapshotUrl(previewCam.id)}
              alt={`Live snapshot from ${previewCam.name}`}
              style={{ width: "100%", borderRadius: 8, border: "1px solid var(--pg-border)" }}
            />
          </div>
        </div>
      )}

      <LiveFaceCameraModal
        open={liveCamOpen}
        onClose={() => setLiveCamOpen(false)}
        onCaptureFile={handleLiveCapture}
      />
    </div>
  );
};
