import React, { useCallback, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { Download, FileText, Search, Trash2 } from "lucide-react";
import { api } from "../api/client";
import { TrendLineChart } from "../components/Charts";
import { SessionStatusPill } from "../components/StatusPill";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";
import type {
  AuditLogItem,
  EnrolledStudentSummary,
  HistorySummary,
  SessionSummary,
} from "../types/api";

export const HistoryPage: React.FC = () => {
  const { user } = useAuth();
  const { pushToast } = useToast();

  const [sessions, setSessions] = useState<SessionSummary[]>([]);
  const [summary, setSummary] = useState<HistorySummary | null>(null);
  const [auditLogs, setAuditLogs] = useState<AuditLogItem[]>([]);
  const [students, setStudents] = useState<EnrolledStudentSummary[]>([]);
  const [loading, setLoading] = useState(true);

  const [search, setSearch] = useState("");
  const [courseFilter, setCourseFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [sectionTab, setSectionTab] = useState<"sessions" | "audit" | "students">("sessions");

  const loadAll = useCallback(async () => {
    setLoading(true);
    try {
      const [sessList, hist, logs, studs] = await Promise.all([
        api.listSessions(),
        api.getHistorySummary(),
        api.listAuditLogs(),
        api.listStudents(),
      ]);
      setSessions(sessList);
      setSummary(hist);
      setAuditLogs(logs);
      setStudents(studs);
    } catch (err) {
      pushToast({
        message: err instanceof Error ? err.message : "Failed to load history.",
        tone: "warning",
      });
    } finally {
      setLoading(false);
    }
  }, [pushToast]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const courses = useMemo(
    () => Array.from(new Set(sessions.map((s) => s.course_code))).sort(),
    [sessions]
  );

  const filteredSessions = useMemo(() => {
    const q = search.trim().toLowerCase();
    return sessions.filter((s) => {
      if (courseFilter && s.course_code !== courseFilter) return false;
      if (statusFilter && s.status !== statusFilter) return false;
      if (
        q &&
        !s.id.toLowerCase().includes(q) &&
        !s.course_code.toLowerCase().includes(q) &&
        !s.course_name.toLowerCase().includes(q)
      ) {
        return false;
      }
      return true;
    });
  }, [sessions, search, courseFilter, statusFilter]);

  const handleDeleteStudent = async (rollNo: string, name: string) => {
    try {
      await api.deleteStudent(rollNo);
      setStudents((prev) => prev.filter((st) => st.roll_no !== rollNo));
      pushToast({
        message: `Removed stored embedding for ${name} (${rollNo}).`,
        tone: "info",
      });
    } catch (err) {
      pushToast({
        message: err instanceof Error ? err.message : "Failed to delete student data.",
        tone: "warning",
      });
    }
  };

  const exportQuery = courseFilter ? `&course_code=${encodeURIComponent(courseFilter)}` : "";

  return (
    <div>
      <div
        style={{
          display: "flex",
          flexWrap: "wrap",
          alignItems: "center",
          justifyContent: "space-between",
          gap: 14,
          marginBottom: 20,
        }}
      >
        <div>
          <h1 style={{ fontSize: "clamp(1.4rem, 2.3vw, 1.85rem)" }}>History and reports</h1>
          <p style={{ margin: "4px 0 0", color: "var(--pg-ink-muted)", fontSize: "0.92rem" }}>
            Filter past classes, inspect attendance verification trends, and export reports.
          </p>
        </div>

        <div style={{ display: "flex", flexWrap: "wrap", gap: 10 }}>
          <a
            href={api.downloadUrl(`/history/export?format=csv${exportQuery}`)}
            className="pg-btn pg-btn-outline"
          >
            <Download size={16} aria-hidden="true" />
            <span>Export CSV</span>
          </a>
          <a
            href={api.downloadUrl(`/history/export?format=pdf${exportQuery}`)}
            className="pg-btn pg-btn-primary"
          >
            <FileText size={16} aria-hidden="true" />
            <span>Export PDF</span>
          </a>
        </div>
      </div>

      {/* Trend chart panel */}
      <section className="pg-panel" style={{ padding: 22, marginBottom: 22 }}>
        <h2 style={{ fontSize: "1.12rem", marginBottom: 12 }}>Attendance and flag trend</h2>
        {loading || !summary ? (
          <div className="pg-skeleton" style={{ height: 210 }} />
        ) : (
          <TrendLineChart data={summary.trend_series} />
        )}
      </section>

      {/* Section tabs + filters */}
      <section className="pg-ledger">
        <div
          style={{
            display: "flex",
            flexWrap: "wrap",
            alignItems: "center",
            justifyContent: "space-between",
            gap: 12,
            padding: "12px 18px",
            borderBottom: "1px solid var(--pg-border)",
            background: "var(--pg-surface-muted)",
          }}
        >
          <div style={{ display: "flex", gap: 8 }}>
            <button
              type="button"
              className={`pg-btn pg-btn-sm ${
                sectionTab === "sessions" ? "pg-btn-primary" : "pg-btn-outline"
              }`}
              onClick={() => setSectionTab("sessions")}
            >
              <span>Sessions ({filteredSessions.length})</span>
            </button>
            <button
              type="button"
              className={`pg-btn pg-btn-sm ${
                sectionTab === "audit" ? "pg-btn-primary" : "pg-btn-outline"
              }`}
              onClick={() => setSectionTab("audit")}
            >
              <span>Audit log ({auditLogs.length})</span>
            </button>
            {user?.role === "admin" && (
              <button
                type="button"
                className={`pg-btn pg-btn-sm ${
                  sectionTab === "students" ? "pg-btn-primary" : "pg-btn-outline"
                }`}
                onClick={() => setSectionTab("students")}
              >
                <span>Enrolled embeddings ({students.length})</span>
              </button>
            )}
          </div>

          {sectionTab === "sessions" && (
            <div style={{ display: "flex", flexWrap: "wrap", gap: 8, alignItems: "center" }}>
              <div style={{ position: "relative", minWidth: 200 }}>
                <Search
                  size={15}
                  aria-hidden="true"
                  style={{
                    position: "absolute",
                    left: 10,
                    top: "50%",
                    transform: "translateY(-50%)",
                    color: "var(--pg-ink-subtle)",
                  }}
                />
                <input
                  type="search"
                  className="pg-input"
                  placeholder="Search course or ID..."
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                  style={{ paddingLeft: 32, paddingTop: 6, paddingBottom: 6 }}
                  aria-label="Search sessions"
                />
              </div>

              <select
                className="pg-select"
                value={courseFilter}
                onChange={(e) => setCourseFilter(e.target.value)}
                style={{ width: "auto", paddingTop: 6, paddingBottom: 6 }}
                aria-label="Filter by course"
              >
                <option value="">All courses</option>
                {courses.map((c) => (
                  <option key={c} value={c}>
                    {c}
                  </option>
                ))}
              </select>

              <select
                className="pg-select"
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value)}
                style={{ width: "auto", paddingTop: 6, paddingBottom: 6 }}
                aria-label="Filter by status"
              >
                <option value="">All statuses</option>
                <option value="pending_photo">Awaiting photo</option>
                <option value="in_review">Needs review</option>
                <option value="finalized">Finalized</option>
              </select>
            </div>
          )}
        </div>

        {sectionTab === "sessions" && (
          <div className="pg-table-wrap">
            <table className="pg-table">
              <thead>
                <tr>
                  <th>Session</th>
                  <th>Course</th>
                  <th>Date</th>
                  <th>Kent present</th>
                  <th>Seen in class</th>
                  <th>Flagged</th>
                  <th>Status</th>
                  <th>Action</th>
                </tr>
              </thead>
              <tbody>
                {filteredSessions.map((s) => (
                  <tr key={s.id}>
                    <td>
                      <strong>{s.id}</strong>
                    </td>
                    <td>
                      {s.course_code} · {s.course_name}
                    </td>
                    <td>{new Date(s.scheduled_at).toLocaleDateString()}</td>
                    <td>{s.kent_present_count}</td>
                    <td>{s.seen_in_class_count}</td>
                    <td>{s.flagged_count}</td>
                    <td>
                      <SessionStatusPill status={s.status} />
                    </td>
                    <td>
                      <Link to={`/sessions/${s.id}`} className="pg-btn pg-btn-outline pg-btn-sm">
                        <span>Open</span>
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {sectionTab === "audit" && (
          <div className="pg-table-wrap">
            <table className="pg-table">
              <thead>
                <tr>
                  <th>Timestamp</th>
                  <th>Actor</th>
                  <th>Action</th>
                  <th>Session</th>
                  <th>Student</th>
                </tr>
              </thead>
              <tbody>
                {auditLogs.map((log) => (
                  <tr key={log.id}>
                    <td>{new Date(log.timestamp).toLocaleString()}</td>
                    <td>
                      {log.actor_email} ({log.actor_role})
                    </td>
                    <td>{log.action.replace(/_/g, " ")}</td>
                    <td>{log.session_id || "—"}</td>
                    <td>{log.target_roll_no || "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {sectionTab === "students" && user?.role === "admin" && (
          <div className="pg-table-wrap">
            <table className="pg-table">
              <thead>
                <tr>
                  <th>Roll number</th>
                  <th>Student name</th>
                  <th>Model</th>
                  <th>Dimensions</th>
                  <th>Action</th>
                </tr>
              </thead>
              <tbody>
                {students.map((st) => (
                  <tr key={st.roll_no}>
                    <td>
                      <strong>{st.roll_no}</strong>
                    </td>
                    <td>{st.name}</td>
                    <td>{st.model_name}</td>
                    <td>{st.embedding_dim}-d vector</td>
                    <td>
                      <button
                        type="button"
                        className="pg-btn pg-btn-coral pg-btn-sm"
                        onClick={() => handleDeleteStudent(st.roll_no, st.name)}
                      >
                        <Trash2 size={14} aria-hidden="true" />
                        <span>Delete student data</span>
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
};
