import React, { useCallback, useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import {
  AlertTriangle,
  CalendarDays,
  Camera,
  Cctv,
  CheckCircle2,
  Globe,
  RefreshCw,
  Upload,
  Users,
  X,
} from "lucide-react";
import { api } from "../api/client";
import { WeeklyBarChart } from "../components/Charts";
import { LiveFaceCameraModal } from "../components/LiveFaceCameraModal";
import { SessionStatusPill } from "../components/StatusPill";
import { UploadDropzone } from "../components/UploadDropzone";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";
import type { ClassroomCamera, HistorySummary, SessionSummary } from "../types/api";

export const DashboardPage: React.FC = () => {
  const { user } = useAuth();
  const { pushToast } = useToast();
  const navigate = useNavigate();

  const [summary, setSummary] = useState<HistorySummary | null>(null);
  const [sessions, setSessions] = useState<SessionSummary[]>([]);
  const [cameras, setCameras] = useState<ClassroomCamera[]>([]);
  const [loading, setLoading] = useState(true);
  const [uploadModalOpen, setUploadModalOpen] = useState(false);
  const [liveCamOpen, setLiveCamOpen] = useState(false);
  const [targetSessionId, setTargetSessionId] = useState<string>("");
  const [uploading, setUploading] = useState(false);
  const [syncingPortal, setSyncingPortal] = useState(false);
  const [progress, setProgress] = useState(0);

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const [hist, sessList, camList] = await Promise.all([
        api.getHistorySummary(),
        api.listSessions(),
        api.listCameras(),
      ]);
      setSummary(hist);
      setSessions(sessList);
      setCameras(camList);
      const preferred =
        hist.today_sessions.find((s) => s.status !== "finalized") ||
        hist.today_sessions[0] ||
        sessList[0];
      if (preferred) setTargetSessionId(preferred.id);
    } catch (err) {
      pushToast({
        message: err instanceof Error ? err.message : "Failed to load dashboard",
        tone: "warning",
      });
    } finally {
      setLoading(false);
    }
  }, [pushToast]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handleQuickUpload = async (photo: File, kentCsv?: File | null) => {
    if (!targetSessionId) return;
    setUploading(true);
    setProgress(5);
    try {
      await api.uploadClassPhoto(targetSessionId, photo, kentCsv, (pct) => setProgress(pct));
      setUploadModalOpen(false);
      pushToast({ message: "Class photo scanned. Opening review.", tone: "success" });
      navigate(`/sessions/${targetSessionId}?scan=1`);
    } catch (err) {
      pushToast({
        message: err instanceof Error ? err.message : "Upload failed",
        tone: "warning",
      });
    } finally {
      setUploading(false);
      setProgress(0);
    }
  };

  const handleCctvQuickCapture = async (session: SessionSummary) => {
    const matchingCam =
      cameras.find((c) => c.room.toLowerCase() === (session.room || "").toLowerCase()) ||
      cameras[0];
    if (!matchingCam) {
      navigate("/cameras");
      return;
    }
    try {
      await api.captureCctvForSession(matchingCam.id, session.id);
      pushToast({
        message: `Captured frame from ${matchingCam.name}. Opening review.`,
        tone: "success",
      });
      navigate(`/sessions/${session.id}?scan=1`);
    } catch (err) {
      pushToast({
        message: err instanceof Error ? err.message : "CCTV capture failed",
        tone: "warning",
      });
    }
  };

  const handlePortalSync = async () => {
    setSyncingPortal(true);
    try {
      const res = await api.syncPortal(targetSessionId || "CS201-TODAY-0900");
      pushToast({ message: res.detail, tone: res.synced ? "success" : "warning" });
      await loadData();
    } catch (err) {
      pushToast({
        message: err instanceof Error ? err.message : "Newton Portal sync failed",
        tone: "warning",
      });
    } finally {
      setSyncingPortal(false);
    }
  };

  const todaySessions = summary?.today_sessions ?? [];
  const activeSessions = todaySessions.length ? todaySessions : sessions.slice(0, 4);
  const canWrite = user?.role !== "viewer";

  return (
    <div>
      <div className="pg-hero-strip">
        <div style={{ maxWidth: 640 }}>
          <h1 style={{ fontSize: "clamp(1.45rem, 2.4vw, 1.95rem)", marginBottom: 4 }}>
            Good day, {user?.full_name.split(" ")[0] ?? "Professor"}
          </h1>
          <p style={{ margin: 0, color: "var(--pg-ink-muted)", fontSize: "0.95rem" }}>
            Compare one flat-floor classroom photo or CCTV snapshot against Kent&apos;s present list.
            AttendanceGuard never marks any student absent automatically.
          </p>
        </div>

        {canWrite && (
          <div style={{ display: "flex", flexWrap: "wrap", gap: 10 }}>
            <button
              type="button"
              className="pg-btn pg-btn-primary pg-btn-lg"
              onClick={() => setUploadModalOpen(true)}
              disabled={sessions.length === 0}
            >
              <Upload size={18} aria-hidden="true" />
              <span>Upload class photo</span>
            </button>
            <button
              type="button"
              className="pg-btn pg-btn-outline"
              onClick={() => setLiveCamOpen(true)}
              disabled={sessions.length === 0}
            >
              <Camera size={17} aria-hidden="true" />
              <span>Live face camera</span>
            </button>
            <button
              type="button"
              className="pg-btn pg-btn-outline"
              onClick={handlePortalSync}
              disabled={syncingPortal}
            >
              <RefreshCw size={16} aria-hidden="true" />
              <span>{syncingPortal ? "Syncing..." : "Sync Newton Portal"}</span>
            </button>
          </div>
        )}
      </div>

      {/* Metric ribbon */}
      <div
        style={{
          display: "grid",
          gridTemplateColumns: "repeat(auto-fit, minmax(190px, 1fr))",
          gap: 14,
          marginTop: 20,
        }}
      >
        {loading ? (
          <>
            <div className="pg-skeleton" style={{ height: 84 }} />
            <div className="pg-skeleton" style={{ height: 84 }} />
            <div className="pg-skeleton" style={{ height: 84 }} />
            <div className="pg-skeleton" style={{ height: 84 }} />
          </>
        ) : (
          <>
            <div className="pg-panel" style={{ padding: "16px 20px" }}>
              <div style={{ display: "flex", alignItems: "center", gap: 8, color: "var(--pg-ink-muted)", fontSize: "0.86rem" }}>
                <CalendarDays size={15} aria-hidden="true" />
                <span>Sessions today</span>
              </div>
              <div className="font-heading" style={{ fontSize: "1.75rem", fontWeight: 700, marginTop: 6 }}>
                {todaySessions.length}
              </div>
            </div>

            <div className="pg-panel" style={{ padding: "16px 20px" }}>
              <div style={{ display: "flex", alignItems: "center", gap: 8, color: "var(--pg-amber-ink)", fontSize: "0.86rem" }}>
                <AlertTriangle size={15} aria-hidden="true" />
                <span>Pending review</span>
              </div>
              <div className="font-heading" style={{ fontSize: "1.75rem", fontWeight: 700, marginTop: 6 }}>
                {summary?.totals.pending_review_sessions ?? 0}
              </div>
            </div>

            <div className="pg-panel" style={{ padding: "16px 20px" }}>
              <div style={{ display: "flex", alignItems: "center", gap: 8, color: "var(--pg-teal-ink)", fontSize: "0.86rem" }}>
                <CheckCircle2 size={15} aria-hidden="true" />
                <span>Finalized classes</span>
              </div>
              <div className="font-heading" style={{ fontSize: "1.75rem", fontWeight: 700, marginTop: 6 }}>
                {summary?.totals.finalized_sessions ?? 0}
              </div>
            </div>

            <Link to="/cameras" className="pg-panel" style={{ padding: "16px 20px", textDecoration: "none" }}>
              <div style={{ display: "flex", alignItems: "center", gap: 8, color: "var(--pg-indigo-ink)", fontSize: "0.86rem" }}>
                <Cctv size={15} aria-hidden="true" />
                <span>Registered CCTV cams</span>
              </div>
              <div className="font-heading" style={{ fontSize: "1.75rem", fontWeight: 700, marginTop: 6 }}>
                {cameras.length}
              </div>
            </Link>
          </>
        )}
      </div>

      <div className="pg-grid-dash">
        {/* Left: Today's sessions */}
        <section className="pg-ledger" aria-label="Today's sessions">
          <div className="pg-ledger-header">
            <div>
              <h2 style={{ fontSize: "1.15rem" }}>Today&apos;s sessions</h2>
              <span style={{ fontSize: "0.84rem", color: "var(--pg-ink-muted)" }}>
                Upload a photo, capture from room CCTV, or review flags
              </span>
            </div>
            <Link to="/history" className="pg-btn pg-btn-outline pg-btn-sm">
              <span>All sessions</span>
            </Link>
          </div>

          {loading ? (
            <div style={{ padding: 20, display: "grid", gap: 12 }}>
              <div className="pg-skeleton" style={{ height: 64 }} />
              <div className="pg-skeleton" style={{ height: 64 }} />
            </div>
          ) : activeSessions.length === 0 ? (
            <div style={{ padding: 28, color: "var(--pg-ink-muted)" }}>
              No sessions scheduled yet for your account.
            </div>
          ) : (
            <div>
              {activeSessions.map((sess) => (
                <div key={sess.id} className="pg-session-row">
                  <div>
                    <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: 10 }}>
                      <strong className="font-heading" style={{ fontSize: "1.05rem" }}>
                        {sess.course_code} · {sess.course_name}
                      </strong>
                      <SessionStatusPill status={sess.status} />
                    </div>
                    <div
                      style={{
                        display: "flex",
                        flexWrap: "wrap",
                        gap: 14,
                        marginTop: 6,
                        fontSize: "0.85rem",
                        color: "var(--pg-ink-muted)",
                      }}
                    >
                      <span>{sess.section || "All sections"}</span>
                      <span>Room {sess.room || "TBD"}</span>
                      <span style={{ display: "inline-flex", alignItems: "center", gap: 5 }}>
                        <Users size={14} aria-hidden="true" />
                        Kent present: {sess.kent_present_count}
                      </span>
                      <span>Seen: {sess.seen_in_class_count}</span>
                      <span>Flagged: {sess.flagged_count}</span>
                    </div>
                  </div>
                  <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                    {canWrite && cameras.length > 0 && sess.status === "pending_photo" && (
                      <button
                        type="button"
                        className="pg-btn pg-btn-outline pg-btn-sm"
                        onClick={() => handleCctvQuickCapture(sess)}
                      >
                        <Cctv size={14} aria-hidden="true" />
                        <span>Capture CCTV</span>
                      </button>
                    )}
                    <Link
                      to={`/sessions/${sess.id}`}
                      className={`pg-btn pg-btn-sm ${
                        sess.status === "pending_photo" ? "pg-btn-primary" : "pg-btn-outline"
                      }`}
                    >
                      <span>{sess.status === "pending_photo" ? "Upload class photo" : "Review session"}</span>
                    </Link>
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>

        {/* Right: Weekly chart & Portal bridge */}
        <div style={{ display: "grid", gap: 20 }}>
          <section className="pg-panel" style={{ padding: 22 }} aria-label="Weekly verification chart">
            <div style={{ marginBottom: 14 }}>
              <h2 style={{ fontSize: "1.15rem" }}>Weekly verification overview</h2>
              <p style={{ margin: "3px 0 0", fontSize: "0.86rem", color: "var(--pg-ink-muted)" }}>
                Students verified in class vs. suspected proxy flags over the last 7 days
              </p>
            </div>
            {loading || !summary ? (
              <div className="pg-skeleton" style={{ height: 210 }} />
            ) : (
              <WeeklyBarChart data={summary.weekly_series} />
            )}
          </section>

          <section className="pg-panel" style={{ padding: 20 }}>
            <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 10 }}>
              <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                <Globe size={18} color="var(--pg-primary)" aria-hidden="true" />
                <h2 style={{ fontSize: "1.06rem" }}>Newton Portal bridge</h2>
              </div>
              <Link to="/portal" className="pg-btn pg-btn-outline pg-btn-sm">
                <span>Configure</span>
              </Link>
            </div>
            <p style={{ margin: "8px 0 0", fontSize: "0.86rem", color: "var(--pg-ink-muted)" }}>
              Pull Kent rosters directly from Newton Portal and push signed attendance back once
              finalized.
            </p>
          </section>
        </div>
      </div>

      {/* Quick upload modal */}
      {uploadModalOpen && (
        <div className="pg-modal-backdrop" role="dialog" aria-modal="true" aria-labelledby="upload-modal-title">
          <div className="pg-modal" style={{ maxWidth: 620 }}>
            <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 16 }}>
              <h2 id="upload-modal-title" style={{ fontSize: "1.25rem" }}>
                Upload class photo
              </h2>
              <button
                type="button"
                className="pg-btn pg-btn-ghost pg-btn-sm"
                onClick={() => setUploadModalOpen(false)}
                aria-label="Close upload dialog"
              >
                <X size={18} />
              </button>
            </div>

            <div style={{ marginBottom: 16 }}>
              <label
                htmlFor="modal-session-select"
                style={{ display: "block", fontWeight: 600, fontSize: "0.88rem", marginBottom: 6 }}
              >
                Select class session
              </label>
              <select
                id="modal-session-select"
                className="pg-select"
                value={targetSessionId}
                onChange={(e) => setTargetSessionId(e.target.value)}
              >
                {sessions.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.course_code} — {s.course_name} ({s.id})
                  </option>
                ))}
              </select>
            </div>

            <UploadDropzone
              onUpload={handleQuickUpload}
              uploading={uploading}
              progress={progress}
            />
          </div>
        </div>
      )}

      <LiveFaceCameraModal
        open={liveCamOpen}
        onClose={() => setLiveCamOpen(false)}
        onCaptureFile={(file) => handleQuickUpload(file)}
      />
    </div>
  );
};
