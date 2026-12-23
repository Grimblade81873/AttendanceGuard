import type {
  AuditLogItem,
  CameraTestResult,
  ClassroomCamera,
  DemoAccount,
  EnrolledStudentSummary,
  HistorySummary,
  PortalConfig,
  PortalTestResult,
  SessionDetail,
  SessionSummary,
  SystemSettings,
  ThemeConfig,
  UserSummary,
} from "../types/api";

const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined) || "/api/v1";
const API_ORIGIN = /^https?:\/\//i.test(API_BASE) ? new URL(API_BASE).origin : "";
const TOKEN_KEY = "attendanceguard_token";

export function getStoredToken(): string | null {
  return localStorage.getItem(TOKEN_KEY) || localStorage.getItem("proxyguard_token");
}

export function setStoredToken(token: string | null): void {
  if (token) {
    localStorage.setItem(TOKEN_KEY, token);
  } else {
    localStorage.removeItem(TOKEN_KEY);
    localStorage.removeItem("proxyguard_token");
  }
}

export function resolveApiUrl(path: string): string {
  const fullPath =
    path.startsWith("http://") || path.startsWith("https://")
      ? path
      : API_ORIGIN && path.startsWith("/api/")
        ? `${API_ORIGIN}${path}`
        : path;
  const token = getStoredToken();
  const sep = fullPath.includes("?") ? "&" : "?";
  return token ? `${fullPath}${sep}token=${encodeURIComponent(token)}` : fullPath;
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const token = getStoredToken();
  const headers = new Headers(init.headers);
  if (token && !headers.has("Authorization")) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  if (!(init.body instanceof FormData) && !headers.has("Content-Type") && init.body) {
    headers.set("Content-Type", "application/json");
  }

  const res = await fetch(`${API_BASE}${path}`, { ...init, headers });
  if (!res.ok) {
    let message = `Request failed (${res.status})`;
    try {
      const err = await res.json();
      if (err && typeof err.detail === "string") {
        message = err.detail;
      }
    } catch {
      // ignore non-json errors
    }
    throw new Error(message);
  }
  return (await res.json()) as T;
}

export const api = {
  getTheme: () => request<ThemeConfig>("/theme"),
  getDemoAccounts: () =>
    request<{ demo_mode: boolean; accounts: DemoAccount[] }>("/auth/demo-accounts"),
  login: (email: string, password: string) =>
    request<{ access_token: string; token_type: string; user: UserSummary }>("/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    }),
  me: () => request<UserSummary>("/auth/me"),
  listSessions: (params?: { course_code?: string; status?: string; search?: string }) => {
    const q = new URLSearchParams();
    if (params?.course_code) q.set("course_code", params.course_code);
    if (params?.status) q.set("status", params.status);
    if (params?.search) q.set("search", params.search);
    const qs = q.toString();
    return request<SessionSummary[]>(`/sessions${qs ? `?${qs}` : ""}`);
  },
  getSession: (sessionId: string) => request<SessionDetail>(`/sessions/${sessionId}`),
  uploadClassPhoto: (
    sessionId: string,
    photoFile: File,
    kentCsvFile?: File | null,
    onProgress?: (pct: number) => void,
    merge = false
  ): Promise<SessionDetail> => {
    return new Promise((resolve, reject) => {
      const form = new FormData();
      form.append("photo", photoFile);
      if (kentCsvFile) {
        form.append("kent_csv", kentCsvFile);
      }
      const xhr = new XMLHttpRequest();
      const qs = merge ? "?merge=true" : "";
      xhr.open("POST", `${API_BASE}/sessions/${sessionId}/upload${qs}`);
      const token = getStoredToken();
      if (token) {
        xhr.setRequestHeader("Authorization", `Bearer ${token}`);
      }
      xhr.upload.onprogress = (ev) => {
        if (ev.lengthComputable && onProgress) {
          onProgress(Math.round((ev.loaded / ev.total) * 85));
        }
      };
      xhr.onload = () => {
        if (onProgress) onProgress(100);
        if (xhr.status >= 200 && xhr.status < 300) {
          resolve(JSON.parse(xhr.responseText) as SessionDetail);
        } else {
          try {
            const err = JSON.parse(xhr.responseText);
            reject(new Error(err.detail || `Upload failed (${xhr.status})`));
          } catch {
            reject(new Error(`Upload failed (${xhr.status})`));
          }
        }
      };
      xhr.onerror = () => reject(new Error("Network error while uploading class photo."));
      xhr.send(form);
    });
  },
  setDecision: (
    sessionId: string,
    rollNo: string,
    decision: "approved" | "rejected" | "pending",
    note?: string
  ) =>
    request<SessionDetail>(
      `/sessions/${sessionId}/records/${encodeURIComponent(rollNo)}/decision`,
      {
        method: "POST",
        body: JSON.stringify({ decision, note }),
      }
    ),
  finalizeSession: (sessionId: string) =>
    request<SessionDetail>(`/sessions/${sessionId}/finalize`, {
      method: "POST",
      body: JSON.stringify({ acknowledge_pending: true }),
    }),
  pushSessionToPortal: (sessionId: string) =>
    request<{ ok: boolean; session_id: string; webhook_status?: string; detail: string }>(
      `/sessions/${sessionId}/push-portal`,
      { method: "POST" }
    ),
  getHistorySummary: () => request<HistorySummary>("/history/summary"),
  listAuditLogs: (sessionId?: string) =>
    request<AuditLogItem[]>(`/audit${sessionId ? `?session_id=${encodeURIComponent(sessionId)}` : ""}`),
  listStudents: () => request<EnrolledStudentSummary[]>("/students"),
  deleteStudent: (rollNo: string) =>
    request<{ deleted: boolean; roll_no: string }>(`/students/${encodeURIComponent(rollNo)}`, {
      method: "DELETE",
    }),
  getSettings: () => request<SystemSettings>("/settings"),
  updateSettings: (payload: {
    face_match_threshold?: number;
    photo_retention_hours?: number;
    face_tiled_detection?: boolean;
  }) =>
    request<SystemSettings>("/settings", {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  purgePhotos: () =>
    request<{ sessions_cleaned: number; files_deleted: number }>("/maintenance/purge-photos", {
      method: "POST",
    }),
  // Cameras & CCTV
  listCameras: () => request<ClassroomCamera[]>("/cameras"),
  createCamera: (payload: {
    name: string;
    room: string;
    camera_type: string;
    stream_url: string;
    username?: string;
  }) =>
    request<ClassroomCamera>("/cameras", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  deleteCamera: (cameraId: number) =>
    request<{ deleted: boolean; camera_id: number }>(`/cameras/${cameraId}`, {
      method: "DELETE",
    }),
  testCamera: (cameraId: number) =>
    request<CameraTestResult>(`/cameras/${cameraId}/test`, { method: "POST" }),
  captureCctvForSession: (cameraId: number, sessionId: string, merge = false) =>
    request<SessionDetail>(
      `/cameras/${cameraId}/capture-session/${encodeURIComponent(sessionId)}?merge=${merge}`,
      { method: "POST" }
    ),
  cameraSnapshotUrl: (cameraId: number) =>
    resolveApiUrl(`${API_BASE}/cameras/${cameraId}/snapshot`),
  // Newton Portal
  getPortalConfig: () => request<PortalConfig>("/portal/config"),
  updatePortalConfig: (payload: Partial<PortalConfig> & { portal_api_token?: string }) =>
    request<PortalConfig>("/portal/config", {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  testPortalConnection: () => request<PortalTestResult>("/portal/test", { method: "POST" }),
  syncPortal: (sessionId = "CS201-TODAY-0900") =>
    request<{
      synced: boolean;
      session_id?: string;
      sessions_updated: number;
      students_synced: number;
      detail: string;
    }>(`/portal/sync?session_id=${encodeURIComponent(sessionId)}`, { method: "POST" }),
  downloadUrl: (path: string) => resolveApiUrl(`${API_BASE}${path}`),
};
