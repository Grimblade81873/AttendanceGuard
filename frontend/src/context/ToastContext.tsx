import React, { createContext, useCallback, useContext, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { CheckCircle2, Info, X } from "lucide-react";

export interface ToastItem {
  id: string;
  message: string;
  tone?: "info" | "success" | "warning";
  actionLabel?: string;
  onAction?: () => void;
}

interface ToastContextValue {
  pushToast: (toast: Omit<ToastItem, "id">) => void;
}

const ToastContext = createContext<ToastContextValue | null>(null);

export const ToastProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [toasts, setToasts] = useState<ToastItem[]>([]);

  const dismiss = useCallback((id: string) => {
    setToasts((prev) => prev.filter((t) => t.id !== id));
  }, []);

  const pushToast = useCallback(
    (toast: Omit<ToastItem, "id">) => {
      const id = `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`;
      setToasts((prev) => [...prev.slice(-3), { ...toast, id }]);
      window.setTimeout(() => dismiss(id), 5500);
    },
    [dismiss]
  );

  return (
    <ToastContext.Provider value={{ pushToast }}>
      {children}
      <div className="pg-toast-wrap" role="status" aria-live="polite">
        <AnimatePresence>
          {toasts.map((t) => (
            <motion.div
              key={t.id}
              initial={{ opacity: 0, y: 14 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: 10 }}
              className="pg-toast"
              style={{
                borderLeftColor:
                  t.tone === "success"
                    ? "var(--pg-teal)"
                    : t.tone === "warning"
                    ? "var(--pg-amber)"
                    : "var(--pg-primary)",
              }}
            >
              <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                {t.tone === "success" ? (
                  <CheckCircle2 size={18} color="#0E9F8E" aria-hidden="true" />
                ) : (
                  <Info size={18} color="#818CF8" aria-hidden="true" />
                )}
                <span style={{ fontSize: "0.9rem" }}>{t.message}</span>
              </div>
              <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
                {t.actionLabel && t.onAction && (
                  <button
                    type="button"
                    className="pg-btn pg-btn-sm"
                    style={{
                      background: "rgba(255,255,255,0.14)",
                      color: "#fff",
                    }}
                    onClick={() => {
                      t.onAction?.();
                      dismiss(t.id);
                    }}
                  >
                    {t.actionLabel}
                  </button>
                )}
                <button
                  type="button"
                  aria-label="Dismiss notification"
                  onClick={() => dismiss(t.id)}
                  style={{
                    background: "transparent",
                    border: "none",
                    color: "#cbd5e1",
                    padding: 4,
                    display: "grid",
                    placeItems: "center",
                  }}
                >
                  <X size={15} />
                </button>
              </div>
            </motion.div>
          ))}
        </AnimatePresence>
      </div>
    </ToastContext.Provider>
  );
};

export function useToast(): ToastContextValue {
  const ctx = useContext(ToastContext);
  if (!ctx) throw new Error("useToast must be used inside ToastProvider");
  return ctx;
}
