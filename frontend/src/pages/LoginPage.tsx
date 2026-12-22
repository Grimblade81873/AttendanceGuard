import React, { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Lock, UserCheck } from "lucide-react";
import { api } from "../api/client";
import { useAuth } from "../context/AuthContext";
import { useTheme } from "../context/ThemeContext";
import type { DemoAccount } from "../types/api";

export const LoginPage: React.FC = () => {
  const { login } = useAuth();
  const { portalTheme } = useTheme();
  const navigate = useNavigate();

  const [email, setEmail] = useState("ananya.mehta@nst.edu");
  const [password, setPassword] = useState("Password123!");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [demoAccounts, setDemoAccounts] = useState<DemoAccount[]>([]);

  useEffect(() => {
    api
      .getDemoAccounts()
      .then((res) => {
        if (res.demo_mode) setDemoAccounts(res.accounts);
      })
      .catch(() => {});
  }, []);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      await login(email, password);
      navigate("/", { replace: true });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not sign in.");
    } finally {
      setSubmitting(false);
    }
  };

  const handleDemoFill = async (acct: DemoAccount) => {
    setEmail(acct.email);
    setPassword(acct.password);
    setError(null);
    setSubmitting(true);
    try {
      await login(acct.email, acct.password);
      navigate("/", { replace: true });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Demo login failed.");
    } finally {
      setSubmitting(false);
    }
  };

  const logoSrc = portalTheme.logo_url || "/nst-logo-alt.png";

  return (
    <div
      style={{
        minHeight: "100vh",
        display: "grid",
        gridTemplateColumns: "repeat(auto-fit, minmax(320px, 1fr))",
        background: "var(--pg-bg)",
      }}
    >
      <section
        style={{
          background: "var(--pg-slate)",
          color: "#F6F7F9",
          padding: "44px clamp(24px, 5vw, 64px)",
          display: "flex",
          flexDirection: "column",
          justifyContent: "space-between",
          gap: 32,
        }}
      >
        {/* Newton School of Technology official logo placed cleanly on its own */}
        <div>
          <div
            style={{
              display: "inline-flex",
              alignItems: "center",
              background: "#FFFFFF",
              padding: "10px 16px",
              borderRadius: 10,
              boxShadow: "0 8px 20px rgba(0, 0, 0, 0.25)",
            }}
          >
            <img
              src={logoSrc}
              alt={portalTheme.brand_name}
              style={{ height: 32, width: "auto", display: "block" }}
              onError={(e) => {
                e.currentTarget.src = "/nst-logo-alt.png";
              }}
            />
          </div>
        </div>

        <div style={{ maxWidth: 480 }}>
          <h1
            style={{
              fontSize: "clamp(1.9rem, 3.2vw, 2.7rem)",
              lineHeight: 1.12,
              color: "#FFFFFF",
              marginBottom: 16,
            }}
          >
            Verify every student face across the classroom before attendance locks.
          </h1>
          <p style={{ color: "#CBD5E1", fontSize: "1rem", margin: 0 }}>
            Upload a podium snapshot, connect room CCTV, or use the live facial camera.
            Multi-scale recognition checks every seat against Kent records and guides retakes for
            any unclear flat-floor table area.
          </p>
        </div>

        <div
          style={{
            borderTop: "1px solid rgba(255,255,255,0.12)",
            paddingTop: 18,
            display: "grid",
            gap: 8,
            fontSize: "0.86rem",
            color: "#CBD5E1",
          }}
        >
          <span>• Stores face embeddings only — never raw student photos</span>
          <span>• Class photos purge automatically after the configured retention window</span>
          <span>• Connected to Newton Portal &amp; classroom CCTV feeds</span>
        </div>
      </section>

      <section
        style={{
          display: "grid",
          placeItems: "center",
          padding: "36px clamp(20px, 5vw, 56px)",
        }}
      >
        <div className="pg-panel" style={{ width: "100%", maxWidth: 440, padding: 30 }}>
          {/* AttendanceGuard product heading placed separately from the NST emblem */}
          <div style={{ marginBottom: 18, paddingBottom: 14, borderBottom: "1px solid var(--pg-border)" }}>
            <div className="pg-product-wordmark" style={{ fontSize: "1.22rem" }}>
              <span className="pg-product-dot" aria-hidden="true" />
              <span>{portalTheme.app_name || "AttendanceGuard"}</span>
            </div>
            <div style={{ fontSize: "0.84rem", color: "var(--pg-ink-muted)", marginTop: 2 }}>
              Classroom attendance &amp; CCTV verification workspace
            </div>
          </div>

          <h2 style={{ fontSize: "1.45rem", marginBottom: 6 }}>Faculty sign in</h2>
          <p style={{ margin: "0 0 20px", color: "var(--pg-ink-muted)", fontSize: "0.92rem" }}>
            Sign in to view your classes and verify today&apos;s Kent attendance.
          </p>

          {portalTheme.auth_provider === "oidc" && (
            <div
              className="pg-pill pg-pill-indigo"
              style={{ width: "100%", borderRadius: 8, padding: "10px 12px", marginBottom: 18 }}
            >
              <Lock size={15} aria-hidden="true" />
              <span>Newton Portal OIDC SSO is active on this deployment.</span>
            </div>
          )}

          {error && (
            <div
              role="alert"
              className="pg-pill pg-pill-coral"
              style={{ width: "100%", borderRadius: 8, padding: "10px 12px", marginBottom: 16 }}
            >
              <span>{error}</span>
            </div>
          )}

          <form onSubmit={handleSubmit} style={{ display: "grid", gap: 14 }}>
            <div>
              <label
                htmlFor="login-email"
                style={{ display: "block", fontWeight: 600, fontSize: "0.88rem", marginBottom: 6 }}
              >
                Institution email
              </label>
              <input
                id="login-email"
                type="email"
                className="pg-input"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                required
                autoComplete="email"
              />
            </div>

            <div>
              <label
                htmlFor="login-password"
                style={{ display: "block", fontWeight: 600, fontSize: "0.88rem", marginBottom: 6 }}
              >
                Password
              </label>
              <input
                id="login-password"
                type="password"
                className="pg-input"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                required
                autoComplete="current-password"
              />
            </div>

            <button
              type="submit"
              className="pg-btn pg-btn-primary pg-btn-lg"
              disabled={submitting}
              style={{ marginTop: 4 }}
            >
              <UserCheck size={17} aria-hidden="true" />
              <span>{submitting ? "Signing in..." : "Sign in"}</span>
            </button>
          </form>

          {demoAccounts.length > 0 && (
            <div
              style={{
                marginTop: 22,
                paddingTop: 18,
                borderTop: "1px solid var(--pg-border)",
              }}
            >
              <div style={{ fontSize: "0.84rem", fontWeight: 600, color: "var(--pg-ink-muted)", marginBottom: 10 }}>
                Demo mode quick sign in
              </div>
              <div style={{ display: "grid", gap: 8 }}>
                {demoAccounts.map((acct) => (
                  <button
                    key={acct.email}
                    type="button"
                    className="pg-btn pg-btn-outline pg-btn-sm"
                    style={{ justifyContent: "space-between", width: "100%" }}
                    disabled={submitting}
                    onClick={() => handleDemoFill(acct)}
                  >
                    <span>{acct.full_name}</span>
                    <span className="pg-pill pg-pill-neutral" style={{ padding: "2px 8px" }}>
                      {acct.role.charAt(0).toUpperCase() + acct.role.slice(1)}
                    </span>
                  </button>
                ))}
              </div>
            </div>
          )}
        </div>
      </section>
    </div>
  );
};
