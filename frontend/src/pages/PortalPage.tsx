import React, { useCallback, useEffect, useState } from "react";
import { CheckCircle2, Globe, Link2, RefreshCw, Save, ShieldCheck } from "lucide-react";
import { api, getStoredToken } from "../api/client";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";
import type { PortalConfig, PortalTestResult } from "../types/api";

declare global {
  namespace JSX {
    interface IntrinsicElements {
      "attendanceguard-upload": React.DetailedHTMLProps<
        React.HTMLAttributes<HTMLElement> & {
          "session-id"?: string;
          "api-base"?: string;
          token?: string;
        },
        HTMLElement
      >;
    }
  }
}

export const PortalPage: React.FC = () => {
  const { user } = useAuth();
  const { pushToast } = useToast();

  const [config, setConfig] = useState<PortalConfig | null>(null);
  const [testResult, setTestResult] = useState<PortalTestResult | null>(null);
  const [portalUrl, setPortalUrl] = useState("");
  const [portalToken, setPortalToken] = useState("");
  const [kentAdapter, setKentAdapter] = useState<"csv" | "api">("csv");
  const [kentApiUrl, setKentApiUrl] = useState("");
  const [authProvider, setAuthProvider] = useState<"local" | "oidc">("local");
  const [oidcIssuer, setOidcIssuer] = useState("");
  const [webhookUrl, setWebhookUrl] = useState("");
  const [saving, setSaving] = useState(false);
  const [testing, setTesting] = useState(false);
  const [syncing, setSyncing] = useState(false);

  const loadConfig = useCallback(async () => {
    try {
      const cfg = await api.getPortalConfig();
      setConfig(cfg);
      setPortalUrl(cfg.portal_base_url);
      setKentAdapter(cfg.kent_adapter);
      setKentApiUrl(cfg.kent_api_base_url);
      setAuthProvider(cfg.auth_provider);
      setOidcIssuer(cfg.oidc_issuer_url);
      setWebhookUrl(cfg.finalize_webhook_url);
    } catch {
      // ignore
    }
  }, []);

  useEffect(() => {
    loadConfig();
  }, [loadConfig]);

  const canWrite = user?.role !== "viewer";

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!canWrite) return;
    setSaving(true);
    try {
      const updated = await api.updatePortalConfig({
        portal_base_url: portalUrl,
        portal_api_token: portalToken || undefined,
        kent_adapter: kentAdapter,
        kent_api_base_url: kentApiUrl,
        auth_provider: authProvider,
        oidc_issuer_url: oidcIssuer,
        finalize_webhook_url: webhookUrl,
      });
      setConfig(updated);
      setPortalToken("");
      pushToast({ message: "Newton Portal connector settings saved.", tone: "success" });
    } catch (err) {
      pushToast({
        message: err instanceof Error ? err.message : "Could not save portal settings.",
        tone: "warning",
      });
    } finally {
      setSaving(false);
    }
  };

  const handleTest = async () => {
    setTesting(true);
    try {
      const res = await api.testPortalConnection();
      setTestResult(res);
      pushToast({
        message: res.ok
          ? "Newton Portal connection checks passed."
          : "Some portal checks require attention.",
        tone: res.ok ? "success" : "warning",
      });
    } catch (err) {
      pushToast({
        message: err instanceof Error ? err.message : "Connection test failed.",
        tone: "warning",
      });
    } finally {
      setTesting(false);
    }
  };

  const handleSync = async () => {
    setSyncing(true);
    try {
      const res = await api.syncPortal("CS201-TODAY-0900");
      pushToast({ message: res.detail, tone: res.synced ? "success" : "warning" });
    } catch (err) {
      pushToast({
        message: err instanceof Error ? err.message : "Portal sync failed.",
        tone: "warning",
      });
    } finally {
      setSyncing(false);
    }
  };

  return (
    <div style={{ maxWidth: 1020 }}>
      <div className="pg-hero-strip" style={{ marginBottom: 22 }}>
        <div>
          <h1 style={{ fontSize: "clamp(1.4rem, 2.3vw, 1.85rem)", marginBottom: 4 }}>
            Newton Portal connector
          </h1>
          <p style={{ margin: 0, color: "var(--pg-ink-muted)", fontSize: "0.93rem" }}>
            Connect AttendanceGuard to the Newton School of Technology portal for Kent roster sync,
            OIDC faculty SSO, embedded widgets, and HMAC-signed attendance callbacks.
          </p>
        </div>

        <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
          <button type="button" className="pg-btn pg-btn-outline" onClick={handleTest} disabled={testing}>
            <ShieldCheck size={16} aria-hidden="true" />
            <span>{testing ? "Testing..." : "Test portal connection"}</span>
          </button>
          {canWrite && (
            <button type="button" className="pg-btn pg-btn-primary" onClick={handleSync} disabled={syncing}>
              <RefreshCw size={16} aria-hidden="true" />
              <span>{syncing ? "Syncing..." : "Sync Kent roster"}</span>
            </button>
          )}
        </div>
      </div>

      {testResult && (
        <section className="pg-panel" style={{ padding: 18, marginBottom: 20 }}>
          <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 12 }}>
            <CheckCircle2
              size={18}
              color={testResult.ok ? "var(--pg-teal)" : "var(--pg-amber)"}
              aria-hidden="true"
            />
            <strong>Connection diagnostics</strong>
            <span style={{ fontSize: "0.82rem", color: "var(--pg-ink-subtle)" }}>
              Checked {new Date(testResult.checked_at).toLocaleTimeString()}
            </span>
          </div>
          <div style={{ display: "grid", gap: 8 }}>
            {testResult.checks.map((chk) => (
              <div
                key={chk.name}
                style={{
                  display: "flex",
                  justifyContent: "space-between",
                  gap: 12,
                  flexWrap: "wrap",
                  padding: "9px 12px",
                  borderRadius: 8,
                  background: "var(--pg-surface-muted)",
                  fontSize: "0.88rem",
                }}
              >
                <strong>{chk.name}</strong>
                <span style={{ color: "var(--pg-ink-muted)" }}>{chk.detail}</span>
              </div>
            ))}
          </div>
        </section>
      )}

      <div className="pg-grid-dash" style={{ marginTop: 0 }}>
        {/* Portal connection settings form */}
        <form onSubmit={handleSave} className="pg-panel" style={{ padding: 22, display: "grid", gap: 14 }}>
          <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
            <Globe size={18} color="var(--pg-primary)" aria-hidden="true" />
            <h2 style={{ fontSize: "1.12rem" }}>Portal endpoints and credentials</h2>
          </div>

          <div>
            <label htmlFor="portal-url" style={{ display: "block", fontWeight: 600, fontSize: "0.86rem", marginBottom: 4 }}>
              Newton Portal base URL
            </label>
            <input
              id="portal-url"
              className="pg-input"
              placeholder="https://portal.newtonschool.co"
              value={portalUrl}
              disabled={!canWrite}
              onChange={(e) => setPortalUrl(e.target.value)}
            />
          </div>

          <div>
            <label htmlFor="portal-token" style={{ display: "block", fontWeight: 600, fontSize: "0.86rem", marginBottom: 4 }}>
              Portal API token {config?.portal_token_configured ? "(configured)" : ""}
            </label>
            <input
              id="portal-token"
              type="password"
              className="pg-input"
              placeholder="Enter or rotate service token"
              value={portalToken}
              disabled={!canWrite}
              onChange={(e) => setPortalToken(e.target.value)}
            />
          </div>

          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(170px, 1fr))", gap: 10 }}>
            <div>
              <label htmlFor="kent-mode" style={{ display: "block", fontWeight: 600, fontSize: "0.86rem", marginBottom: 4 }}>
                Kent sync mode
              </label>
              <select
                id="kent-mode"
                className="pg-select"
                value={kentAdapter}
                disabled={!canWrite}
                onChange={(e) => setKentAdapter(e.target.value as "csv" | "api")}
              >
                <option value="csv">CSV Export Adapter</option>
                <option value="api">REST API Adapter</option>
              </select>
            </div>
            <div>
              <label htmlFor="sso-mode" style={{ display: "block", fontWeight: 600, fontSize: "0.86rem", marginBottom: 4 }}>
                Faculty authentication
              </label>
              <select
                id="sso-mode"
                className="pg-select"
                value={authProvider}
                disabled={!canWrite}
                onChange={(e) => setAuthProvider(e.target.value as "local" | "oidc")}
              >
                <option value="local">Local Faculty Auth</option>
                <option value="oidc">Newton Portal OIDC SSO</option>
              </select>
            </div>
          </div>

          <div>
            <label htmlFor="kent-api-url" style={{ display: "block", fontWeight: 600, fontSize: "0.86rem", marginBottom: 4 }}>
              Kent API URL (for REST API mode)
            </label>
            <input
              id="kent-api-url"
              className="pg-input"
              placeholder="https://kent.nst.internal/api"
              value={kentApiUrl}
              disabled={!canWrite}
              onChange={(e) => setKentApiUrl(e.target.value)}
            />
          </div>

          <div>
            <label htmlFor="oidc-issuer" style={{ display: "block", fontWeight: 600, fontSize: "0.86rem", marginBottom: 4 }}>
              OIDC SSO issuer URL
            </label>
            <input
              id="oidc-issuer"
              className="pg-input"
              placeholder="https://sso.newtonschool.co/realms/faculty"
              value={oidcIssuer}
              disabled={!canWrite}
              onChange={(e) => setOidcIssuer(e.target.value)}
            />
          </div>

          <div>
            <label htmlFor="webhook-url" style={{ display: "block", fontWeight: 600, fontSize: "0.86rem", marginBottom: 4 }}>
              Finalize attendance webhook URL
            </label>
            <input
              id="webhook-url"
              className="pg-input"
              placeholder="https://portal.newtonschool.co/api/attendance/webhook"
              value={webhookUrl}
              disabled={!canWrite}
              onChange={(e) => setWebhookUrl(e.target.value)}
            />
          </div>

          {canWrite && (
            <button type="submit" className="pg-btn pg-btn-primary" disabled={saving}>
              <Save size={16} aria-hidden="true" />
              <span>{saving ? "Saving..." : "Save portal connector"}</span>
            </button>
          )}
        </form>

        {/* Live Web Component & Embed Preview */}
        <div style={{ display: "grid", gap: 18 }}>
          <section className="pg-panel" style={{ padding: 22 }}>
            <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 8 }}>
              <Link2 size={18} color="var(--pg-primary)" aria-hidden="true" />
              <h2 style={{ fontSize: "1.12rem" }}>Live portal embed widget</h2>
            </div>
            <p style={{ margin: "0 0 14px", fontSize: "0.86rem", color: "var(--pg-ink-muted)" }}>
              Drop this custom element directly into any Newton Portal faculty course page:
            </p>
            <attendanceguard-upload
              session-id="CS201-TODAY-0900"
              api-base="/api/v1"
              token={getStoredToken() || ""}
            />
          </section>

          <section className="pg-panel" style={{ padding: 22 }}>
            <h2 style={{ fontSize: "1.06rem", marginBottom: 8 }}>Integration snippets</h2>
            <pre
              style={{
                margin: 0,
                background: "var(--pg-surface-muted)",
                padding: 12,
                borderRadius: 8,
                fontSize: "0.79rem",
                overflowX: "auto",
                whiteSpace: "pre-wrap",
                wordBreak: "break-word",
                maxWidth: "100%",
              }}
            >{`<!-- 1. Web Component -->
<script src="/attendanceguard-upload.js"></script>
<attendanceguard-upload session-id="CS201-TODAY-0900"></attendanceguard-upload>

<!-- 2. Iframe Embed -->
<iframe src="/embed/session/CS201-TODAY-0900" width="100%" height="760"></iframe>`}</pre>
          </section>
        </div>
      </div>
    </div>
  );
};
