import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { api } from "../api/client";
import type { ThemeConfig } from "../types/api";

type ColorMode = "light" | "dark";

interface ThemeContextValue {
  mode: ColorMode;
  toggleMode: () => void;
  setMode: (mode: ColorMode) => void;
  portalTheme: ThemeConfig;
}

const DEFAULT_PORTAL_THEME: ThemeConfig = {
  app_name: "AttendanceGuard",
  brand_name: "Newton School of Technology",
  primary_color: "#0673F9",
  accent_color: "#0E9F8E",
  logo_url: "/nst-logo-alt.png",
  demo_mode: true,
  auth_provider: "local",
};

const ThemeContext = createContext<ThemeContextValue | null>(null);

export const ThemeProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [mode, setModeState] = useState<ColorMode>(() => {
    const saved = localStorage.getItem("attendanceguard_theme_mode");
    return saved === "dark" ? "dark" : "light";
  });
  const [portalTheme, setPortalTheme] = useState<ThemeConfig>(DEFAULT_PORTAL_THEME);

  useEffect(() => {
    document.documentElement.setAttribute("data-theme", mode);
    localStorage.setItem("attendanceguard_theme_mode", mode);
  }, [mode]);

  useEffect(() => {
    api
      .getTheme()
      .then((cfg) => {
        setPortalTheme(cfg);
        if (cfg.primary_color) {
          document.documentElement.style.setProperty("--pg-primary", cfg.primary_color);
        }
        if (cfg.accent_color) {
          document.documentElement.style.setProperty("--pg-accent", cfg.accent_color);
        }
      })
      .catch(() => {});
  }, []);

  const setMode = useCallback((m: ColorMode) => setModeState(m), []);
  const toggleMode = useCallback(() => {
    setModeState((prev) => (prev === "light" ? "dark" : "light"));
  }, []);

  return (
    <ThemeContext.Provider value={{ mode, toggleMode, setMode, portalTheme }}>
      {children}
    </ThemeContext.Provider>
  );
};

export function useTheme(): ThemeContextValue {
  const ctx = useContext(ThemeContext);
  if (!ctx) throw new Error("useTheme must be used inside ThemeProvider");
  return ctx;
}
