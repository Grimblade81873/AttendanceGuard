import React, { useCallback, useEffect, useMemo, useState } from "react";
import { useParams, useSearchParams } from "react-router-dom";
import { AnimatePresence, motion, useReducedMotion } from "framer-motion";
import {
  AlertTriangle,
  Camera,
  Cctv,
  Check,
  CheckCircle2,
  Download,
  Eye,
  FileJson,
  Globe,
  Lock,
  RotateCcw,
  ScanFace,
  ShieldAlert,
  Sparkles,
  Users,
  X,
} from "lucide-react";
import { api } from "../api/client";
import { LiveFaceCameraModal } from "../components/LiveFaceCameraModal";
import { PhotoScanStage } from "../components/PhotoScanStage";
import { SessionStatusPill, StudentDecisionPill } from "../components/StatusPill";
import { UploadDropzone } from "../components/UploadDropzone";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";
import type { ClassroomCamera, SessionDetail, SessionStudentRecord } from "../types/api";

function useCountUp(target: number, active: boolean): number {
  const prefersReducedMotion = useReducedMotion();
  const [value, setValue] = useState(target);

  useEffect(() => {
    if (!active || prefersReducedMotion) {
      setValue(target);
      return;
    }
    const duration = 900;
    const start = performance.now();
    let raf = 0;

    const tick = (now: number) => {
      const progress = Math.min(1, (now - start) / duration);
      const eased = 1 - Math.pow(1 - progress, 3);
      setValue(Math.round(target * eased));
      if (progress < 1) {
        raf = requestAnimationFrame(tick);
      }
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [target, active, prefersReducedMotion]);

  return value;
}

export const SessionReviewPage: React.FC = () => {
  const { sessionId = "" } = useParams();
  const [searchParams, setSearchParams] = useSearchParams();
  const { user } = useAuth();
  const { pushToast } = useToast();
  const prefersReducedMotion = useReducedMotion();

  const [session, setSession] = useState<SessionDetail | null>(null);
  const [cameras, setCameras] = useState<ClassroomCamera[]>([]);
  const [selectedCameraId, setSelectedCameraId] = useState<number | "">("");
  const [loading, setLoading] = useState(true);
  const [uploading, setUploading] = useState(false);
  const [uploadProgress, setUploadProgress] = useState(0);
  const [scanningActive, setScanningActive] = useState(false);
  const [countAnimate, setCountAnimate] = useState(false);
  const [highlightedRoll, setHighlightedRoll] = useState<string | null>(null);
  const [activeTab, setActiveTab] = useState<"flagged" | "missed" | "verified">("flagged");
  const [confirmFinalizeOpen, setConfirmFinalizeOpen] = useState(false);
  const [finalizing, setFinalizing] = useState(false);
  const [pushingPortal, setPushingPortal] = useState(false);
  const [uploadMode, setUploadMode] = useState<"none" | "replace" | "retake">("none");
  const [liveCameraOpen, setLiveCameraOpen] = useState(false);
  const [liveCameraMerge, setLiveCameraMerge] = useState(false);
  const [capturingCctv, setCapturingCctv] = useState(false);

  const loadSession = useCallback(async () => {
    if (!sessionId) return;
    setLoading(true);
    try {
      const [data, camList] = await Promise.all([
        api.getSession(sessionId),
        api.listCameras().catch(() => [] as ClassroomCamera[]),
      ]);
      setSession(data);
      setCameras(camList);
      if (camList.length > 0) {
        const roomCam =
          camList.find((c) => c.room.toLowerCase() === (data.room || "").toLowerCase()) ||
          camList[0];
        setSelectedCameraId(roomCam.id);
      }
      if (searchParams.get("scan") === "1" && data.has_photo) {
        setScanningActive(true);
        setCountAnimate(true);
        setSearchParams({}, { replace: true });
      }
    } catch (err) {
      pushToast({
        message: err instanceof Error ? err.message : "Could not load session.",
        tone: "warning",
      });
    } finally {
      setLoading(false);
    }
  }, [sessionId, searchParams, setSearchParams, pushToast]);

  useEffect(() => {
    loadSession();
  }, [loadSession]);

  const handleUpload = async (photo: File, kentCsv?: File | null, merge = false) => {
    if (!sessionId) return;
    setUploading(true);
    setUploadProgress(5);
    try {
      const updated = await api.uploadClassPhoto(
        sessionId,
        photo,
        kentCsv,
        (pct) => setUploadProgress(pct),
        merge
      );
      setSession(updated);
      setUploadMode("none");
      if (updated.no_faces_found) {
        pushToast({
          message: "No faces found. Try a brighter photo taken from the front of the class.",
          tone: "warning",
        });
      } else {
        setScanningActive(true);
        setCountAnimate(true);
        if (merge) {
          pushToast({
            message: "Retake photo merged with earlier classroom matches.",
            tone: "success",
          });
        }
      }
    } catch (err) {
      pushToast({
        message: err instanceof Error ? err.message : "Photo upload failed.",
        tone: "warning",
      });
    } finally {
      setUploading(false);
      setUploadProgress(0);
    }
  };

  const handleCctvCapture = async (merge = false) => {
    if (!session || !selectedCameraId) return;
    setCapturingCctv(true);
    try {
      const updated = await api.captureCctvForSession(Number(selectedCameraId), session.id, merge);
      setSession(updated);
      setScanningActive(true);
      setCountAnimate(true);
      pushToast({
        message: merge
          ? "CCTV retake snapshot merged with session."
          : "Captured snapshot from classroom CCTV.",
        tone: "success",
      });
    } catch (err) {
      pushToast({
        message: err instanceof Error ? err.message : "CCTV snapshot failed.",
        tone: "warning",
      });
    } finally {
      setCapturingCctv(false);
    }
  };

  const handleDecision = async (
    record: SessionStudentRecord,
    decision: "approved" | "rejected"
  ) => {
    if (!session) return;
    const prevDecision = record.decision;
    try {
      const updated = await api.setDecision(session.id, record.roll_no, decision);
      setSession(updated);
      pushToast({
        message: `${record.student_name} marked ${decision}.`,
        tone: decision === "approved" ? "success" : "info",
        actionLabel: "Undo",
        onAction: async () => {
          const restored = await api.setDecision(
            session.id,
            record.roll_no,
            prevDecision === "approved" || prevDecision === "rejected"
              ? prevDecision
              : "pending"
          );
          setSession(restored);
        },
      });
    } catch (err) {
      pushToast({
        message: err instanceof Error ? err.message : "Failed to save decision.",
        tone: "warning",
      });
    }
  };

  const handleResetDecision = async (record: SessionStudentRecord) => {
    if (!session) return;
    try {
      const updated = await api.setDecision(session.id, record.roll_no, "pending");
      setSession(updated);
    } catch (err) {
      pushToast({
        message: err instanceof Error ? err.message : "Failed to reset decision.",
        tone: "warning",
      });
    }
  };

  const handleFinalize = async () => {
    if (!session) return;
    setFinalizing(true);
    try {
      const updated = await api.finalizeSession(session.id);
      setSession(updated);
      setConfirmFinalizeOpen(false);
      pushToast({
        message: `Attendance finalized for ${updated.course_code}.`,
        tone: "success",
      });
    } catch (err) {
      pushToast({
        message: err instanceof Error ? err.message : "Could not finalize attendance.",
        tone: "warning",
      });
    } finally {
      setFinalizing(false);
    }
  };

  const handlePushPortal = async () => {
    if (!session) return;
    setPushingPortal(true);
    try {
      const res = await api.pushSessionToPortal(session.id);
      pushToast({ message: res.detail, tone: res.ok ? "success" : "warning" });
      await loadSession();
    } catch (err) {
      pushToast({
        message: err instanceof Error ? err.message : "Failed to push to Newton Portal.",
        tone: "warning",
      });
    } finally {
      setPushingPortal(false);
    }
  };

  const kentCount = useCountUp(session?.kent_present_count ?? 0, countAnimate);
  const seenCount = useCountUp(session?.seen_in_class_count ?? 0, countAnimate);
  const flaggedCount = useCountUp(session?.flagged_count ?? 0, countAnimate);

  const grouped = useMemo(() => {
    const records = session?.student_records ?? [];
    const flaggedPending = records.filter(
      (r) => r.category === "suspected_proxy" && r.decision === "pending"
    );
    const flaggedResolved = records.filter(
      (r) => r.category === "suspected_proxy" && r.decision !== "pending"
    );
    const missed = records.filter((r) => r.category === "missed_scan");
    const verified = records.filter((r) => r.category === "verified");
    return { flaggedPending, flaggedResolved, missed, verified };
  }, [session]);

  const canWrite = user?.role !== "viewer";
  const sq = session?.scan_quality;

  if (loading) {
    return (
      <div style={{ display: "grid", gap: 18 }}>
        <div className="pg-skeleton" style={{ height: 66 }} />
        <div className="pg-skeleton" style={{ height: 420 }} />
      </div>
    );
  }

  if (!session) {
    return (
      <div className="pg-panel" style={{ padding: 28 }}>
        <h2>Session not found</h2>
        <p style={{ color: "var(--pg-ink-muted)" }}>
          This session may belong to another faculty member or no longer exists.
        </p>
      </div>
    );
  }

  return (
    <div>
      {/* Header strip */}
      <div
        style={{
          display: "flex",
          flexWrap: "wrap",
          alignItems: "center",
          justifyContent: "space-between",
          gap: 14,
          marginBottom: 18,
        }}
      >
        <div>
          <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: 10 }}>
            <h1 style={{ fontSize: "clamp(1.35rem, 2.2vw, 1.8rem)" }}>
              {session.course_code} · {session.course_name}
            </h1>
            <SessionStatusPill status={session.status} />
          </div>
          <p style={{ margin: "4px 0 0", fontSize: "0.88rem", color: "var(--pg-ink-muted)" }}>
            {session.section || "Section A"} · Room {session.room || "Main Hall"} ·{" "}
            {new Date(session.scheduled_at).toLocaleString()}
          </p>
        </div>

        <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
          <a
            href={api.downloadUrl(`/sessions/${session.id}/export?format=csv`)}
            className="pg-btn pg-btn-outline pg-btn-sm"
          >
            <Download size={15} aria-hidden="true" />
            <span>Export CSV</span>
          </a>
          <a
            href={api.downloadUrl(`/sessions/${session.id}/export?format=json`)}
            className="pg-btn pg-btn-outline pg-btn-sm"
          >
            <FileJson size={15} aria-hidden="true" />
            <span>Export JSON</span>
          </a>
          {canWrite && (
            <button
              type="button"
              className="pg-btn pg-btn-outline pg-btn-sm"
              disabled={pushingPortal}
              onClick={handlePushPortal}
            >
              <Globe size={15} aria-hidden="true" />
              <span>{pushingPortal ? "Pushing..." : "Push to Newton Portal"}</span>
            </button>
          )}
          {canWrite && (
            <button
              type="button"
              className="pg-btn pg-btn-primary"
              onClick={() => setConfirmFinalizeOpen(true)}
            >
              <Lock size={16} aria-hidden="true" />
              <span>Finalize attendance</span>
            </button>
          )}
        </div>
      </div>

      {/* Slim summary strip */}
      <div className="pg-summary-strip" style={{ marginBottom: 16 }}>
        <div className="pg-summary-cell">
          <div className="pg-summary-label">
            <Users size={16} color="var(--pg-primary)" aria-hidden="true" />
            <span>Marked present on Kent</span>
          </div>
          <div className="pg-summary-value">{kentCount}</div>
        </div>
        <div className="pg-summary-cell">
          <div className="pg-summary-label">
            <Eye size={16} color="var(--pg-teal)" aria-hidden="true" />
            <span>Seen in class</span>
          </div>
          <div className="pg-summary-value" style={{ color: "var(--pg-teal)" }}>
            {seenCount}
          </div>
        </div>
        <div className="pg-summary-cell">
          <div className="pg-summary-label">
            <AlertTriangle size={16} color="var(--pg-amber)" aria-hidden="true" />
            <span>Flagged</span>
          </div>
          <div className="pg-summary-value" style={{ color: "var(--pg-amber-ink)" }}>
            {flaggedCount}
          </div>
        </div>
      </div>

      {/* Scan Readability & Retake Area Report */}
      {sq && session.has_photo && (
        <div
          className="pg-panel"
          style={{
            padding: "14px 18px",
            marginBottom: 16,
            borderLeft: sq.retake_recommended
              ? "4px solid var(--pg-amber)"
              : "4px solid var(--pg-teal)",
          }}
        >
          <div
            style={{
              display: "flex",
              flexWrap: "wrap",
              alignItems: "center",
              justifyContent: "space-between",
              gap: 12,
            }}
          >
            <div style={{ display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
              <Sparkles
                size={17}
                color={sq.retake_recommended ? "var(--pg-amber)" : "var(--pg-teal)"}
                aria-hidden="true"
              />
              <strong style={{ fontSize: "0.94rem" }}>
                Scanned {sq.faces_detected} face(s) · {sq.readable_faces} clearly readable (
                {sq.readability_percent}%)
              </strong>
              {sq.low_clarity_faces > 0 && (
                <span className="pg-pill pg-pill-amber">
                  {sq.low_clarity_faces} low clarity
                </span>
              )}
              <span style={{ fontSize: "0.86rem", color: "var(--pg-ink-muted)" }}>
                {sq.guidance_message}
              </span>
            </div>

            {canWrite && sq.retake_recommended && (
              <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                <button
                  type="button"
                  className="pg-btn pg-btn-outline pg-btn-sm"
                  onClick={() => setUploadMode((m) => (m === "retake" ? "none" : "retake"))}
                >
                  <Camera size={14} aria-hidden="true" />
                  <span>Upload retake for unclear area</span>
                </button>
                <button
                  type="button"
                  className="pg-btn pg-btn-outline pg-btn-sm"
                  onClick={() => {
                    setLiveCameraMerge(true);
                    setLiveCameraOpen(true);
                  }}
                >
                  <ScanFace size={14} aria-hidden="true" />
                  <span>Retake via live camera</span>
                </button>
              </div>
            )}
          </div>

          {sq.retake_zones.length > 0 && (
            <div style={{ display: "grid", gap: 6, marginTop: 10 }}>
              {sq.retake_zones.map((z) => (
                <div
                  key={z.zone_id}
                  style={{
                    fontSize: "0.84rem",
                    padding: "8px 10px",
                    borderRadius: 6,
                    background: "var(--pg-amber-tint)",
                    color: "var(--pg-amber-ink)",
                  }}
                >
                  <strong>{z.label}:</strong> {z.reason}. {z.instruction}
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      <div className="pg-grid-review">
        {/* Left: Photo stage or upload + CCTV + live camera */}
        <section style={{ display: "grid", gap: 14 }}>
          {!session.has_photo && !session.photo_deleted_at ? (
            <div className="pg-panel" style={{ padding: 24, display: "grid", gap: 16 }}>
              <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                <Camera size={20} color="var(--pg-primary)" aria-hidden="true" />
                <h2 style={{ fontSize: "1.12rem" }}>
                  No class photo yet. Upload one to check who is in the room.
                </h2>
              </div>

              {canWrite && (
                <>
                  <div
                    style={{
                      display: "flex",
                      flexWrap: "wrap",
                      gap: 10,
                      alignItems: "center",
                      padding: "12px 14px",
                      borderRadius: 8,
                      background: "var(--pg-surface-muted)",
                    }}
                  >
                    <button
                      type="button"
                      className="pg-btn pg-btn-outline pg-btn-sm"
                      onClick={() => {
                        setLiveCameraMerge(false);
                        setLiveCameraOpen(true);
                      }}
                    >
                      <ScanFace size={15} aria-hidden="true" />
                      <span>Open live face camera</span>
                    </button>
                    {cameras.length > 0 && (
                      <>
                        <select
                          className="pg-select"
                          style={{ width: "auto", padding: "6px 10px" }}
                          value={selectedCameraId}
                          onChange={(e) => setSelectedCameraId(Number(e.target.value))}
                          aria-label="Select room CCTV camera"
                        >
                          {cameras.map((c) => (
                            <option key={c.id} value={c.id}>
                              {c.name} ({c.room})
                            </option>
                          ))}
                        </select>
                        <button
                          type="button"
                          className="pg-btn pg-btn-primary pg-btn-sm"
                          disabled={capturingCctv || !selectedCameraId}
                          onClick={() => handleCctvCapture(false)}
                        >
                          <Cctv size={15} aria-hidden="true" />
                          <span>{capturingCctv ? "Capturing..." : "Capture from room CCTV"}</span>
                        </button>
                      </>
                    )}
                  </div>

                  <UploadDropzone
                    onUpload={(p, c) => handleUpload(p, c, false)}
                    uploading={uploading}
                    progress={uploadProgress}
                  />
                </>
              )}
            </div>
          ) : session.photo_deleted_at ? (
            <div className="pg-panel" style={{ padding: 26 }}>
              <h2 style={{ fontSize: "1.12rem", marginBottom: 6 }}>
                Class photo removed after retention window
              </h2>
              <p style={{ margin: 0, color: "var(--pg-ink-muted)", fontSize: "0.92rem" }}>
                In accordance with privacy policy, the raw and annotated class photos were purged on{" "}
                {new Date(session.photo_deleted_at).toLocaleString()}. Attendance decisions remain
                archived below.
              </p>
            </div>
          ) : (
            <>
              {session.no_faces_found && (
                <div
                  role="alert"
                  className="pg-pill pg-pill-amber"
                  style={{ borderRadius: 8, padding: "11px 14px", width: "100%" }}
                >
                  <AlertTriangle size={17} aria-hidden="true" />
                  <span>
                    No faces found. Try a brighter photo taken from the front of the class.
                  </span>
                </div>
              )}

              <PhotoScanStage
                session={session}
                scanningActive={scanningActive}
                onScanComplete={() => setScanningActive(false)}
                highlightedRoll={highlightedRoll}
                onHoverRoll={setHighlightedRoll}
                onSelectRoll={(rollNo) => {
                  const rec = session.student_records.find((r) => r.roll_no === rollNo);
                  if (rec?.category === "verified") setActiveTab("verified");
                  else if (rec?.category === "missed_scan") setActiveTab("missed");
                }}
              />

              <div
                style={{
                  display: "flex",
                  flexWrap: "wrap",
                  alignItems: "center",
                  justifyContent: "space-between",
                  gap: 10,
                }}
              >
                <div style={{ fontSize: "0.84rem", color: "var(--pg-ink-muted)" }}>
                  Hover a face box or a student row to highlight the match.{" "}
                  {session.unknown_face_count > 0 &&
                    `${session.unknown_face_count} unknown face(s) detected.`}
                </div>
                <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                  {!scanningActive && (
                    <button
                      type="button"
                      className="pg-btn pg-btn-outline pg-btn-sm"
                      onClick={() => {
                        setScanningActive(true);
                        setCountAnimate(true);
                      }}
                    >
                      <ScanFace size={15} aria-hidden="true" />
                      <span>Replay scan</span>
                    </button>
                  )}
                  {canWrite && (
                    <>
                      <button
                        type="button"
                        className="pg-btn pg-btn-outline pg-btn-sm"
                        onClick={() =>
                          setUploadMode((m) => (m === "retake" ? "none" : "retake"))
                        }
                      >
                        <Camera size={15} aria-hidden="true" />
                        <span>{uploadMode === "retake" ? "Hide retake" : "Upload retake"}</span>
                      </button>
                      <button
                        type="button"
                        className="pg-btn pg-btn-outline pg-btn-sm"
                        onClick={() =>
                          setUploadMode((m) => (m === "replace" ? "none" : "replace"))
                        }
                      >
                        <Camera size={15} aria-hidden="true" />
                        <span>{uploadMode === "replace" ? "Hide replace" : "Replace photo"}</span>
                      </button>
                    </>
                  )}
                </div>
              </div>

              {uploadMode !== "none" && canWrite && (
                <UploadDropzone
                  onUpload={(p, c) => handleUpload(p, c, uploadMode === "retake")}
                  uploading={uploading}
                  progress={uploadProgress}
                  compact
                  isRetakeMerge={uploadMode === "retake"}
                  retakeLabel={sq?.retake_zones[0]?.label}
                />
              )}
            </>
          )}
        </section>

        {/* Right: Flagged students review panel */}
        <aside className="pg-ledger" aria-label="Student review list">
          <div
            style={{
              display: "flex",
              borderBottom: "1px solid var(--pg-border)",
              background: "var(--pg-surface-muted)",
            }}
            role="tablist"
          >
            {[
              {
                id: "flagged" as const,
                label: `Flagged (${grouped.flaggedPending.length + grouped.flaggedResolved.length})`,
              },
              { id: "missed" as const, label: `Missed scan (${grouped.missed.length})` },
              { id: "verified" as const, label: `Verified (${grouped.verified.length})` },
            ].map((tab) => (
              <button
                key={tab.id}
                type="button"
                role="tab"
                aria-selected={activeTab === tab.id}
                onClick={() => setActiveTab(tab.id)}
                style={{
                  flex: 1,
                  padding: "12px 10px",
                  border: "none",
                  borderBottom:
                    activeTab === tab.id
                      ? "2px solid var(--pg-primary)"
                      : "2px solid transparent",
                  background: activeTab === tab.id ? "var(--pg-surface)" : "transparent",
                  fontWeight: activeTab === tab.id ? 700 : 500,
                  fontSize: "0.86rem",
                  color: activeTab === tab.id ? "var(--pg-ink)" : "var(--pg-ink-muted)",
                }}
              >
                {tab.label}
              </button>
            ))}
          </div>

          <div style={{ padding: 16 }}>
            {activeTab === "flagged" && (
              <div style={{ display: "grid", gap: 12 }}>
                <div style={{ fontSize: "0.84rem", color: "var(--pg-ink-muted)" }}>
                  Students marked present on Kent who were not seen in the classroom photo.
                </div>

                {grouped.flaggedPending.length === 0 && grouped.flaggedResolved.length === 0 ? (
                  <div className="pg-pill pg-pill-teal" style={{ borderRadius: 8, padding: 12 }}>
                    <CheckCircle2 size={16} aria-hidden="true" />
                    <span>No suspected proxies flagged for this session.</span>
                  </div>
                ) : (
                  <>
                    <AnimatePresence initial={false}>
                      {grouped.flaggedPending.map((rec) => (
                        <motion.div
                          key={rec.roll_no}
                          layout={!prefersReducedMotion}
                          initial={prefersReducedMotion ? false : { opacity: 0, y: 8 }}
                          animate={{ opacity: 1, y: 0 }}
                          exit={prefersReducedMotion ? { opacity: 0 } : { opacity: 0, x: 40 }}
                          transition={{ duration: 0.2 }}
                          onMouseEnter={() => setHighlightedRoll(rec.roll_no)}
                          onMouseLeave={() => setHighlightedRoll(null)}
                          style={{
                            padding: 14,
                            borderRadius: 8,
                            border: "1px solid var(--pg-border)",
                            borderLeft: "4px solid var(--pg-amber)",
                            background: "var(--pg-surface)",
                            display: "grid",
                            gap: 10,
                          }}
                        >
                          <div style={{ display: "flex", justifyContent: "space-between", gap: 10 }}>
                            <div>
                              <strong style={{ fontSize: "0.98rem" }}>{rec.student_name}</strong>
                              <div style={{ fontSize: "0.82rem", color: "var(--pg-ink-muted)" }}>
                                {rec.roll_no} · Kent: Present · Confidence:{" "}
                                {rec.confidence !== null ? rec.confidence.toFixed(2) : "0.00"}
                              </div>
                            </div>
                            <StudentDecisionPill category={rec.category} decision={rec.decision} />
                          </div>

                          {canWrite && (
                            <div style={{ display: "flex", gap: 8 }}>
                              <button
                                type="button"
                                className="pg-btn pg-btn-teal pg-btn-sm"
                                style={{ flex: 1 }}
                                onClick={() => handleDecision(rec, "approved")}
                              >
                                <Check size={15} aria-hidden="true" />
                                <span>Approve</span>
                              </button>
                              <button
                                type="button"
                                className="pg-btn pg-btn-coral pg-btn-sm"
                                style={{ flex: 1 }}
                                onClick={() => handleDecision(rec, "rejected")}
                              >
                                <X size={15} aria-hidden="true" />
                                <span>Reject</span>
                              </button>
                            </div>
                          )}
                        </motion.div>
                      ))}
                    </AnimatePresence>

                    {grouped.flaggedResolved.length > 0 && (
                      <div style={{ marginTop: 8, display: "grid", gap: 8 }}>
                        <div style={{ fontSize: "0.82rem", fontWeight: 600, color: "var(--pg-ink-muted)" }}>
                          Reviewed by teacher ({grouped.flaggedResolved.length})
                        </div>
                        {grouped.flaggedResolved.map((rec) => (
                          <div
                            key={rec.roll_no}
                            style={{
                              padding: "10px 12px",
                              borderRadius: 8,
                              border: "1px solid var(--pg-border)",
                              display: "flex",
                              alignItems: "center",
                              justifyContent: "space-between",
                              gap: 10,
                              background: "var(--pg-surface-muted)",
                            }}
                          >
                            <div>
                              <div style={{ fontWeight: 600, fontSize: "0.9rem" }}>
                                {rec.student_name}
                              </div>
                              <div style={{ fontSize: "0.8rem", color: "var(--pg-ink-muted)" }}>
                                {rec.roll_no}
                              </div>
                            </div>
                            <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
                              <StudentDecisionPill category={rec.category} decision={rec.decision} />
                              {canWrite && (
                                <button
                                  type="button"
                                  className="pg-btn pg-btn-ghost pg-btn-sm"
                                  aria-label={`Undo decision for ${rec.student_name}`}
                                  onClick={() => handleResetDecision(rec)}
                                >
                                  <RotateCcw size={14} />
                                </button>
                              )}
                            </div>
                          </div>
                        ))}
                      </div>
                    )}
                  </>
                )}
              </div>
            )}

            {activeTab === "missed" && (
              <div style={{ display: "grid", gap: 10 }}>
                <div style={{ fontSize: "0.84rem", color: "var(--pg-ink-muted)" }}>
                  Students spotted in the classroom photo who are not marked present on Kent.
                </div>
                {grouped.missed.length === 0 ? (
                  <p style={{ color: "var(--pg-ink-subtle)", fontSize: "0.9rem" }}>
                    No missed Kent scans detected.
                  </p>
                ) : (
                  grouped.missed.map((rec) => (
                    <div
                      key={rec.roll_no}
                      onMouseEnter={() => setHighlightedRoll(rec.roll_no)}
                      onMouseLeave={() => setHighlightedRoll(null)}
                      style={{
                        padding: 12,
                        borderRadius: 8,
                        border:
                          highlightedRoll === rec.roll_no
                            ? "2px solid var(--pg-primary)"
                            : "1px solid var(--pg-border)",
                        display: "grid",
                        gap: 8,
                      }}
                    >
                      <div style={{ display: "flex", justifyContent: "space-between", gap: 8 }}>
                        <div>
                          <strong>{rec.student_name}</strong>
                          <div style={{ fontSize: "0.82rem", color: "var(--pg-ink-muted)" }}>
                            {rec.roll_no} · Match: {(rec.confidence ?? 0).toFixed(2)}
                          </div>
                        </div>
                        <StudentDecisionPill category={rec.category} decision={rec.decision} />
                      </div>
                      {canWrite && rec.decision === "pending" && (
                        <div style={{ display: "flex", gap: 8 }}>
                          <button
                            type="button"
                            className="pg-btn pg-btn-teal pg-btn-sm"
                            style={{ flex: 1 }}
                            onClick={() => handleDecision(rec, "approved")}
                          >
                            <Check size={14} aria-hidden="true" />
                            <span>Approve</span>
                          </button>
                          <button
                            type="button"
                            className="pg-btn pg-btn-outline pg-btn-sm"
                            style={{ flex: 1 }}
                            onClick={() => handleDecision(rec, "rejected")}
                          >
                            <X size={14} aria-hidden="true" />
                            <span>Reject</span>
                          </button>
                        </div>
                      )}
                    </div>
                  ))
                )}
              </div>
            )}

            {activeTab === "verified" && (
              <div style={{ display: "grid", gap: 8 }}>
                {grouped.verified.length === 0 ? (
                  <p style={{ color: "var(--pg-ink-subtle)", fontSize: "0.9rem" }}>
                    No verified face matches yet.
                  </p>
                ) : (
                  grouped.verified.map((rec) => (
                    <div
                      key={rec.roll_no}
                      onMouseEnter={() => setHighlightedRoll(rec.roll_no)}
                      onMouseLeave={() => setHighlightedRoll(null)}
                      style={{
                        padding: "10px 12px",
                        borderRadius: 8,
                        border:
                          highlightedRoll === rec.roll_no
                            ? "2px solid var(--pg-teal)"
                            : "1px solid var(--pg-border)",
                        display: "flex",
                        alignItems: "center",
                        justifyContent: "space-between",
                        gap: 10,
                      }}
                    >
                      <div>
                        <strong style={{ fontSize: "0.92rem" }}>{rec.student_name}</strong>
                        <div style={{ fontSize: "0.8rem", color: "var(--pg-ink-muted)" }}>
                          {rec.roll_no} · Match: {(rec.confidence ?? 0).toFixed(2)}
                        </div>
                      </div>
                      <StudentDecisionPill category={rec.category} decision={rec.decision} />
                    </div>
                  ))
                )}
              </div>
            )}
          </div>
        </aside>
      </div>

      {/* Finalize confirmation modal */}
      {confirmFinalizeOpen && (
        <div className="pg-modal-backdrop" role="dialog" aria-modal="true" aria-labelledby="finalize-title">
          <div className="pg-modal">
            <div style={{ display: "flex", alignItems: "center", gap: 10, marginBottom: 10 }}>
              <ShieldAlert size={22} color="var(--pg-primary)" aria-hidden="true" />
              <h2 id="finalize-title" style={{ fontSize: "1.25rem" }}>
                Finalize attendance
              </h2>
            </div>
            <p style={{ margin: "0 0 14px", color: "var(--pg-ink-muted)", fontSize: "0.94rem" }}>
              You are about to lock attendance for <strong>{session.course_code}</strong>.
              {grouped.flaggedPending.length > 0
                ? ` ${grouped.flaggedPending.length} unreviewed flag(s) will remain marked as needing review and will not be automatically marked absent.`
                : " All flagged entries have been reviewed by you."}
            </p>
            <div style={{ display: "flex", justifyContent: "flex-end", gap: 10 }}>
              <button
                type="button"
                className="pg-btn pg-btn-outline"
                disabled={finalizing}
                onClick={() => setConfirmFinalizeOpen(false)}
              >
                <span>Cancel</span>
              </button>
              <button
                type="button"
                className="pg-btn pg-btn-primary"
                disabled={finalizing}
                onClick={handleFinalize}
              >
                <Lock size={15} aria-hidden="true" />
                <span>{finalizing ? "Finalizing..." : "Confirm finalize"}</span>
              </button>
            </div>
          </div>
        </div>
      )}

      <LiveFaceCameraModal
        open={liveCameraOpen}
        onClose={() => setLiveCameraOpen(false)}
        mergeMode={liveCameraMerge}
        onCaptureFile={(file) => handleUpload(file, null, liveCameraMerge)}
      />
    </div>
  );
};
