import React, { useEffect, useState } from "react";
import { Moon, Save, ScanFace, SlidersHorizontal, Sun, Trash2 } from "lucide-react";
import { api } from "../api/client";
import { useAuth } from "../context/AuthContext";
import { useTheme } from "../context/ThemeContext";
import { useToast } from "../context/ToastContext";
import type { SystemSettings } from "../types/api";

export const SettingsPage: React.FC = () => {
  const { user } = useAuth();
  const { mode, setMode, portalTheme } = useTheme();
  const { pushToast } = useToast();

  const [settings, setSettings] = useState<SystemSettings | null>(null);
  const [threshold, setThreshold] = useState(0.4);
  const [retentionHours, setRetentionHours] = useState(24);
  const [tiledDetection, setTiledDetection] = useState(true);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    api
      .getSettings()
      .then((s) => {
        setSettings(s);
        setThreshold(s.face_match_threshold);
        setRetentionHours(s.photo_retention_hours);
        setTiledDetection(s.face_tiled_detection);
      })
      .catch(() => {});
  }, []);

  const canWrite = user?.role !== "viewer";

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!canWrite) return;
    setSaving(true);
    try {
      const updated = await api.updateSettings({
        face_match_threshold: threshold,
        photo_retention_hours: retentionHours,
        face_tiled_detection: tiledDetection,
      });
      setSettings(updated);
      pushToast({ message: "Settings saved.", tone: "success" });
    } catch (err) {
      pushToast({
        message: err instanceof Error ? err.message : "Could not save settings.",
        tone: "warning",
      });
    } finally {
      setSaving(false);
    }
  };

  const handlePurge = async () => {
    try {
      const res = await api.purgePhotos();
      pushToast({
        message: `Cleaned ${res.sessions_cleaned} expired session(s), removed ${res.files_deleted} file(s).`,
        tone: "info",
      });
    } catch (err) {
      pushToast({
        message: err instanceof Error ? err.message : "Purge failed.",
        tone: "warning",
      });
    }
  };

  return (
    <div style={{ maxWidth: 860 }}>
      <h1 style={{ fontSize: "clamp(1.4rem, 2.3vw, 1.85rem)", marginBottom: 4 }}>Settings</h1>
      <p style={{ margin: "0 0 22px", color: "var(--pg-ink-muted)", fontSize: "0.93rem" }}>
        Tune face recognition sensitivity, tiled detection for flat classrooms, photo retention,
        and display preferences.
      </p>

      <div style={{ display: "grid", gap: 20 }}>
        <form onSubmit={handleSave} className="pg-panel" style={{ padding: 24, display: "grid", gap: 22 }}>
          <div>
            <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 12 }}>
              <label
                htmlFor="threshold-slider"
                style={{ fontWeight: 700, display: "flex", alignItems: "center", gap: 8 }}
              >
                <SlidersHorizontal size={17} color="var(--pg-primary)" aria-hidden="true" />
                <span>Face match confidence threshold</span>
              </label>
              <span className="pg-pill pg-pill-indigo">{threshold.toFixed(2)}</span>
            </div>

            <input
              id="threshold-slider"
              type="range"
              min={0.2}
              max={0.75}
              step={0.02}
              value={threshold}
              disabled={!canWrite}
              onChange={(e) => setThreshold(parseFloat(e.target.value))}
              style={{ width: "100%", marginTop: 12, accentColor: "var(--pg-primary)" }}
            />

            <p style={{ margin: "8px 0 0", fontSize: "0.88rem", color: "var(--pg-ink-muted)" }}>
              Default is <strong>0.40</strong>. Lower values (around 0.34) help match students seated
              farther back or turned slightly sideways, while higher values (0.50+) require a direct
              front view and reduce false positives.
            </p>
          </div>

          <div style={{ borderTop: "1px solid var(--pg-border)", paddingTop: 18 }}>
            <label style={{ display: "flex", alignItems: "flex-start", gap: 10, cursor: canWrite ? "pointer" : "default" }}>
              <input
                type="checkbox"
                checked={tiledDetection}
                disabled={!canWrite}
                onChange={(e) => setTiledDetection(e.target.checked)}
                style={{ marginTop: 3, width: 17, height: 17, accentColor: "var(--pg-primary)" }}
              />
              <div>
                <div style={{ fontWeight: 700, display: "flex", alignItems: "center", gap: 6 }}>
                  <ScanFace size={16} color="var(--pg-primary)" aria-hidden="true" />
                  <span>Multi-scale tiled &amp; low-light face detection</span>
                </div>
                <div style={{ fontSize: "0.86rem", color: "var(--pg-ink-muted)", marginTop: 3 }}>
                  Scans full classroom plus overlapping 2×2 high-res tiles with contrast
                  enhancement so smaller back-table faces in flat classrooms are captured reliably.
                </div>
              </div>
            </label>
          </div>

          <div style={{ borderTop: "1px solid var(--pg-border)", paddingTop: 18 }}>
            <label htmlFor="retention-hours" style={{ fontWeight: 700, display: "block", marginBottom: 6 }}>
              Class photo retention period (hours)
            </label>
            <input
              id="retention-hours"
              type="number"
              min={1}
              max={720}
              className="pg-input"
              style={{ maxWidth: 180 }}
              value={retentionHours}
              disabled={!canWrite}
              onChange={(e) => setRetentionHours(parseInt(e.target.value || "24", 10))}
            />
            <p style={{ margin: "6px 0 0", fontSize: "0.86rem", color: "var(--pg-ink-muted)" }}>
              Uploaded class photos and annotated images are automatically deleted after this window.
              Only numeric attendance records remain.
            </p>
          </div>

          {canWrite && (
            <div style={{ display: "flex", flexWrap: "wrap", gap: 10 }}>
              <button type="submit" className="pg-btn pg-btn-primary" disabled={saving}>
                <Save size={16} aria-hidden="true" />
                <span>{saving ? "Saving..." : "Save settings"}</span>
              </button>
              {user?.role === "admin" && (
                <button type="button" className="pg-btn pg-btn-outline" onClick={handlePurge}>
                  <Trash2 size={16} aria-hidden="true" />
                  <span>Purge expired photos now</span>
                </button>
              )}
            </div>
          )}
        </form>

        {/* Appearance */}
        <section className="pg-panel" style={{ padding: 24 }}>
          <h2 style={{ fontSize: "1.12rem", marginBottom: 6 }}>Appearance</h2>
          <p style={{ margin: "0 0 14px", fontSize: "0.88rem", color: "var(--pg-ink-muted)" }}>
            Choose light or dark mode for classroom projectors or office lighting.
          </p>
          <div style={{ display: "flex", gap: 10 }}>
            <button
              type="button"
              className={`pg-btn ${mode === "light" ? "pg-btn-primary" : "pg-btn-outline"}`}
              onClick={() => setMode("light")}
            >
              <Sun size={16} aria-hidden="true" />
              <span>Light mode</span>
            </button>
            <button
              type="button"
              className={`pg-btn ${mode === "dark" ? "pg-btn-primary" : "pg-btn-outline"}`}
              onClick={() => setMode("dark")}
            >
              <Moon size={16} aria-hidden="true" />
              <span>Dark mode</span>
            </button>
          </div>
        </section>

        {/* Portal integration summary */}
        <section className="pg-panel" style={{ padding: 24 }}>
          <h2 style={{ fontSize: "1.12rem", marginBottom: 6 }}>Portal integration status</h2>
          <p style={{ margin: "0 0 14px", fontSize: "0.88rem", color: "var(--pg-ink-muted)" }}>
            Active institution: <strong>{portalTheme.brand_name}</strong> · Kent adapter:{" "}
            <strong>{settings?.kent_adapter ?? "csv"}</strong> · Auth provider:{" "}
            <strong>{settings?.auth_provider ?? "local"}</strong>
          </p>
          <div
            style={{
              background: "var(--pg-surface-muted)",
              padding: 14,
              borderRadius: 8,
              fontFamily: "monospace",
              fontSize: "0.82rem",
              overflowX: "auto",
            }}
          >
            {`<attendanceguard-upload session-id="CS201-TODAY-0900" api-base="/api/v1"></attendanceguard-upload>`}
          </div>
        </section>
      </div>
    </div>
  );
};
