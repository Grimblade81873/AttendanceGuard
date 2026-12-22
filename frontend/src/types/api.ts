export type UserRole = "teacher" | "admin" | "viewer";

export interface UserSummary {
  id: number;
  email: string;
  full_name: string;
  role: UserRole;
  provider: string;
}

export interface DemoAccount {
  email: string;
  full_name: string;
  role: UserRole;
  password: string;
}

export interface RetakeZone {
  zone_id: string;
  label: string;
  bbox_norm: [number, number, number, number];
  affected_faces: number;
  reason: string;
  instruction: string;
}

export interface ScanQuality {
  faces_detected: number;
  readable_faces: number;
  low_clarity_faces: number;
  matched_faces: number;
  unmatched_unknown_faces: number;
  readability_percent: number;
  retake_recommended: boolean;
  guidance_message: string;
  retake_zones: RetakeZone[];
  flat_room_tips: string[];
}

export interface SessionSummary {
  id: string;
  course_code: string;
  course_name: string;
  section?: string | null;
  room?: string | null;
  teacher_id: number;
  teacher_name: string;
  scheduled_at: string;
  status: "pending_photo" | "in_review" | "finalized";
  kent_present_count: number;
  seen_in_class_count: number;
  flagged_count: number;
  missed_scan_count: number;
  unknown_face_count: number;
  pending_flags_count: number;
  has_photo: boolean;
  photo_deleted_at?: string | null;
  photo_expires_at?: string | null;
  finalized_at?: string | null;
  webhook_status?: string | null;
}

export interface SessionStudentRecord {
  roll_no: string;
  student_name: string;
  kent_status: "present" | "absent" | "not_listed";
  seen_in_photo: boolean;
  confidence: number | null;
  bbox: [number, number, number, number] | null;
  category: "verified" | "suspected_proxy" | "missed_scan";
  decision: "pending" | "approved" | "rejected" | "auto_verified";
  decision_note?: string | null;
  decided_at?: string | null;
}

export interface UnknownFace {
  face_index: number;
  bbox: [number, number, number, number];
  det_score: number;
  best_similarity: number;
}

export interface SessionDetail extends SessionSummary {
  image_width?: number | null;
  image_height?: number | null;
  match_threshold_used?: number | null;
  photo_url?: string | null;
  annotated_url?: string | null;
  no_faces_found: boolean;
  scan_quality?: ScanQuality | null;
  student_records: SessionStudentRecord[];
  unknown_faces: UnknownFace[];
}

export interface WeeklyBucket {
  day: string;
  date: string;
  verified: number;
  flagged: number;
  missed_scan: number;
}

export interface TrendPoint {
  label: string;
  session_id: string;
  course_code: string;
  attendance_rate: number;
  flag_rate: number;
  kent_present: number;
  seen_in_class: number;
  flagged: number;
}

export interface HistorySummary {
  today_sessions: SessionSummary[];
  weekly_series: WeeklyBucket[];
  trend_series: TrendPoint[];
  totals: {
    total_sessions: number;
    finalized_sessions: number;
    pending_review_sessions: number;
    total_flagged: number;
  };
}

export interface AuditLogItem {
  id: number;
  timestamp: string;
  actor_email: string;
  actor_role: string;
  action: string;
  session_id?: string | null;
  target_roll_no?: string | null;
  details: Record<string, unknown>;
}

export interface SystemSettings {
  face_match_threshold: number;
  photo_retention_hours: number;
  face_tiled_detection: boolean;
  face_det_width: number;
  face_det_height: number;
  kent_adapter: string;
  auth_provider: string;
  demo_mode: boolean;
}

export interface ThemeConfig {
  app_name: string;
  brand_name: string;
  primary_color: string;
  accent_color: string;
  logo_url: string;
  demo_mode: boolean;
  auth_provider: string;
}

export interface EnrolledStudentSummary {
  roll_no: string;
  name: string;
  embedding_dim: number;
  template_count: number;
  model_name: string;
  enrolled_at: string;
}

export interface ClassroomCamera {
  id: number;
  name: string;
  room: string;
  camera_type: "rtsp_cctv" | "http_snapshot" | "webcam_kiosk" | "demo_cctv";
  stream_url: string;
  username?: string | null;
  is_active: boolean;
  last_status: string;
  last_captured_at?: string | null;
}

export interface CameraTestResult {
  ok: boolean;
  status: string;
  detail: string;
  resolution?: string | null;
}

export interface PortalConfig {
  institution_code: string;
  portal_base_url: string;
  portal_token_configured: boolean;
  kent_adapter: "csv" | "api";
  kent_api_base_url: string;
  auth_provider: "local" | "oidc";
  oidc_issuer_url: string;
  oidc_client_id: string;
  finalize_webhook_url: string;
  demo_mode: boolean;
  status: string;
}

export interface PortalTestResult {
  ok: boolean;
  checked_at: string;
  checks: Array<{
    name: string;
    status: string;
    detail: string;
  }>;
}
