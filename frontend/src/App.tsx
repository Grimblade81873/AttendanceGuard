import React from "react";
import { Navigate, Route, Routes, useLocation } from "react-router-dom";
import { AnimatePresence, MotionConfig, motion } from "framer-motion";
import { Layout } from "./components/Layout";
import { AuthProvider, useAuth } from "./context/AuthContext";
import { ThemeProvider } from "./context/ThemeContext";
import { ToastProvider } from "./context/ToastContext";
import { CamerasPage } from "./pages/CamerasPage";
import { DashboardPage } from "./pages/DashboardPage";
import { HistoryPage } from "./pages/HistoryPage";
import { LoginPage } from "./pages/LoginPage";
import { PortalPage } from "./pages/PortalPage";
import { SessionReviewPage } from "./pages/SessionReviewPage";
import { SettingsPage } from "./pages/SettingsPage";

const ProtectedShell: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const { user, loading } = useAuth();
  if (loading) {
    return (
      <div style={{ padding: 48, maxWidth: 600, margin: "0 auto" }}>
        <div className="pg-skeleton" style={{ height: 48, marginBottom: 16 }} />
        <div className="pg-skeleton" style={{ height: 220 }} />
      </div>
    );
  }
  if (!user) {
    return <Navigate to="/login" replace />;
  }
  return <Layout>{children}</Layout>;
};

const AnimatedRoutes: React.FC = () => {
  const location = useLocation();
  const { user } = useAuth();

  return (
    <AnimatePresence mode="wait">
      <motion.div
        key={location.pathname}
        initial={{ opacity: 0, y: 6 }}
        animate={{ opacity: 1, y: 0 }}
        exit={{ opacity: 0, y: -6 }}
        transition={{ duration: 0.16 }}
      >
        <Routes location={location}>
          <Route
            path="/login"
            element={user ? <Navigate to="/" replace /> : <LoginPage />}
          />
          <Route
            path="/"
            element={
              <ProtectedShell>
                <DashboardPage />
              </ProtectedShell>
            }
          />
          <Route
            path="/cameras"
            element={
              <ProtectedShell>
                <CamerasPage />
              </ProtectedShell>
            }
          />
          <Route
            path="/portal"
            element={
              <ProtectedShell>
                <PortalPage />
              </ProtectedShell>
            }
          />
          <Route
            path="/sessions/:sessionId"
            element={
              <ProtectedShell>
                <SessionReviewPage />
              </ProtectedShell>
            }
          />
          <Route
            path="/embed/session/:sessionId"
            element={
              <ProtectedShell>
                <SessionReviewPage />
              </ProtectedShell>
            }
          />
          <Route
            path="/history"
            element={
              <ProtectedShell>
                <HistoryPage />
              </ProtectedShell>
            }
          />
          <Route
            path="/settings"
            element={
              <ProtectedShell>
                <SettingsPage />
              </ProtectedShell>
            }
          />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </motion.div>
    </AnimatePresence>
  );
};

export const App: React.FC = () => {
  return (
    <MotionConfig reducedMotion="user">
      <ThemeProvider>
        <AuthProvider>
          <ToastProvider>
            <AnimatedRoutes />
          </ToastProvider>
        </AuthProvider>
      </ThemeProvider>
    </MotionConfig>
  );
};

export default App;
