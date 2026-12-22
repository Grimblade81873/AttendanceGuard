import React from "react";
import { Link, NavLink, useLocation } from "react-router-dom";
import {
  BarChart3,
  Cctv,
  Globe,
  LayoutDashboard,
  LogOut,
  Moon,
  ScanFace,
  Settings,
  Sun,
} from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { useTheme } from "../context/ThemeContext";

export const Layout: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const { user, logout } = useAuth();
  const { mode, toggleMode, portalTheme } = useTheme();
  const location = useLocation();
  const isEmbed = location.pathname.startsWith("/embed");

  if (isEmbed) {
    return (
      <div className="pg-shell pg-embed">
        <main className="pg-main" style={{ padding: "16px 18px" }}>
          {children}
        </main>
      </div>
    );
  }

  const navItems = [
    { to: "/", label: "Dashboard", short: "Home", icon: LayoutDashboard },
    { to: "/cameras", label: "Cameras and CCTV", short: "CCTV", icon: Cctv },
    { to: "/portal", label: "Newton Portal", short: "Portal", icon: Globe },
    { to: "/history", label: "History and reports", short: "History", icon: BarChart3 },
    { to: "/settings", label: "Settings", short: "Settings", icon: Settings },
  ];

  const logoSrc = portalTheme.logo_url || "/nst-logo-alt.png";

  return (
    <div className="pg-shell">
      <aside className="pg-sidebar" aria-label="Primary navigation">
        {/* Institutional Logo Placement (alone at top of sidebar) */}
        <div className="pg-org-banner">
          <img
            src={logoSrc}
            alt={portalTheme.brand_name}
            onError={(e) => {
              e.currentTarget.src = "/nst-logo-alt.png";
            }}
          />
        </div>

        <nav className="pg-nav">
          {navItems.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.to === "/"}
                className={({ isActive }) => `pg-nav-link ${isActive ? "active" : ""}`}
              >
                <Icon size={18} aria-hidden="true" />
                <span>{item.label}</span>
              </NavLink>
            );
          })}
          {location.pathname.startsWith("/sessions/") && (
            <div className="pg-nav-link active" aria-current="page">
              <ScanFace size={18} aria-hidden="true" />
              <span>Session review</span>
            </div>
          )}
        </nav>

        <div className="pg-sidebar-foot">
          {user && (
            <div className="pg-user-chip">
              <span className="pg-user-name">{user.full_name}</span>
              <span className="pg-user-role">
                Role: {user.role.charAt(0).toUpperCase() + user.role.slice(1)}
              </span>
            </div>
          )}
          <div style={{ display: "flex", gap: 8 }}>
            <button
              type="button"
              className="pg-btn pg-btn-sm"
              onClick={toggleMode}
              style={{
                flex: 1,
                background: "rgba(255,255,255,0.08)",
                color: "#F6F7F9",
              }}
              aria-label={mode === "light" ? "Switch to dark mode" : "Switch to light mode"}
            >
              {mode === "light" ? <Moon size={15} /> : <Sun size={15} />}
              <span>{mode === "light" ? "Dark" : "Light"}</span>
            </button>
            <button
              type="button"
              className="pg-btn pg-btn-sm"
              onClick={logout}
              style={{
                background: "rgba(229, 72, 77, 0.2)",
                color: "#FCA5A5",
              }}
              aria-label="Sign out"
            >
              <LogOut size={15} />
              <span>Sign out</span>
            </button>
          </div>
        </div>
      </aside>

      <div>
        <header className="pg-mobile-bar">
          <div
            style={{
              background: "#FFFFFF",
              borderRadius: 6,
              padding: "4px 8px",
              display: "flex",
              alignItems: "center",
            }}
          >
            <img
              src={logoSrc}
              alt={portalTheme.brand_name}
              style={{ height: 22, width: "auto", display: "block" }}
            />
          </div>
          <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
            <button
              type="button"
              className="pg-btn pg-btn-sm"
              onClick={toggleMode}
              style={{ background: "rgba(255,255,255,0.1)", color: "#fff" }}
              aria-label="Toggle color theme"
            >
              {mode === "light" ? <Moon size={15} /> : <Sun size={15} />}
            </button>
            <button
              type="button"
              className="pg-btn pg-btn-sm"
              onClick={logout}
              style={{ background: "rgba(229,72,77,0.22)", color: "#FCA5A5" }}
              aria-label="Sign out"
            >
              <LogOut size={15} />
            </button>
          </div>
        </header>

        {/* Separate AttendanceGuard product header bar (distinct from NST emblem in sidebar) */}
        <div className="pg-topbar">
          <div className="pg-product-wordmark">
            <span className="pg-product-dot" aria-hidden="true" />
            <span>{portalTheme.app_name || "AttendanceGuard"}</span>
            <span style={{ fontWeight: 400, fontSize: "0.86rem", color: "var(--pg-ink-muted)" }}>
              Classroom face verification
            </span>
          </div>
          <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
            <Link to="/portal" className="pg-pill pg-pill-indigo" style={{ textDecoration: "none" }}>
              <Globe size={13} aria-hidden="true" />
              <span>Newton Portal link</span>
            </Link>
            <Link to="/cameras" className="pg-pill pg-pill-teal" style={{ textDecoration: "none" }}>
              <Cctv size={13} aria-hidden="true" />
              <span>CCTV &amp; camera feeds</span>
            </Link>
          </div>
        </div>

        <main className="pg-main">{children}</main>

        <nav className="pg-mobile-nav" aria-label="Mobile navigation">
          {navItems.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.to === "/"}
                className={({ isActive }) => `pg-mobile-nav-link ${isActive ? "active" : ""}`}
              >
                <Icon size={17} aria-hidden="true" />
                <span>{item.short}</span>
              </NavLink>
            );
          })}
        </nav>
      </div>
    </div>
  );
};
