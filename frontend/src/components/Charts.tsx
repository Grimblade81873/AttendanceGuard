import React from "react";
import type { TrendPoint, WeeklyBucket } from "../types/api";

export const WeeklyBarChart: React.FC<{ data: WeeklyBucket[] }> = ({ data }) => {
  const maxTotal = Math.max(
    1,
    ...data.map((d) => d.verified + d.flagged + d.missed_scan)
  );
  const width = 460;
  const height = 210;
  const padLeft = 30;
  const padBottom = 30;
  const plotW = width - padLeft - 12;
  const plotH = height - padBottom - 16;
  const slotW = plotW / Math.max(1, data.length);
  const barW = Math.min(28, slotW * 0.52);

  return (
    <div style={{ width: "100%" }}>
      <svg
        viewBox={`0 0 ${width} ${height}`}
        style={{ width: "100%", height: "auto", display: "block" }}
        role="img"
        aria-label="Weekly verification summary chart"
      >
        {[0, 0.5, 1].map((tick) => {
          const y = 16 + plotH * (1 - tick);
          const val = Math.round(maxTotal * tick);
          return (
            <g key={tick}>
              <line
                x1={padLeft}
                y1={y}
                x2={width - 8}
                y2={y}
                stroke="var(--pg-border)"
                strokeDasharray="3 3"
              />
              <text
                x={padLeft - 6}
                y={y + 4}
                textAnchor="end"
                fontSize="10"
                fill="var(--pg-ink-subtle)"
              >
                {val}
              </text>
            </g>
          );
        })}

        {data.map((bucket, i) => {
          const cx = padLeft + slotW * i + slotW / 2;
          const x = cx - barW / 2;
          const verifiedH = (bucket.verified / maxTotal) * plotH;
          const flaggedH = (bucket.flagged / maxTotal) * plotH;
          const missedH = (bucket.missed_scan / maxTotal) * plotH;

          const yVerified = 16 + plotH - verifiedH;
          const yFlagged = yVerified - flaggedH;
          const yMissed = yFlagged - missedH;

          return (
            <g key={bucket.date}>
              {bucket.verified > 0 && (
                <rect
                  x={x}
                  y={yVerified}
                  width={barW}
                  height={verifiedH}
                  rx={3}
                  fill="var(--pg-teal)"
                >
                  <title>{`${bucket.day}: ${bucket.verified} verified`}</title>
                </rect>
              )}
              {bucket.flagged > 0 && (
                <rect
                  x={x}
                  y={yFlagged}
                  width={barW}
                  height={flaggedH}
                  rx={2}
                  fill="var(--pg-amber)"
                >
                  <title>{`${bucket.day}: ${bucket.flagged} flagged`}</title>
                </rect>
              )}
              {bucket.missed_scan > 0 && (
                <rect
                  x={x}
                  y={yMissed}
                  width={barW}
                  height={missedH}
                  rx={2}
                  fill="var(--pg-primary)"
                >
                  <title>{`${bucket.day}: ${bucket.missed_scan} missed scan`}</title>
                </rect>
              )}
              <text
                x={cx}
                y={height - 8}
                textAnchor="middle"
                fontSize="11"
                fill="var(--pg-ink-muted)"
                fontWeight="500"
              >
                {bucket.day}
              </text>
            </g>
          );
        })}
      </svg>

      <div
        style={{
          display: "flex",
          flexWrap: "wrap",
          gap: 16,
          marginTop: 8,
          fontSize: "0.82rem",
          color: "var(--pg-ink-muted)",
        }}
      >
        <span style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
          <span style={{ width: 10, height: 10, borderRadius: 2, background: "var(--pg-teal)" }} />
          Verified
        </span>
        <span style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
          <span style={{ width: 10, height: 10, borderRadius: 2, background: "var(--pg-amber)" }} />
          Flagged proxy
        </span>
        <span style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
          <span style={{ width: 10, height: 10, borderRadius: 2, background: "var(--pg-primary)" }} />
          Missed scan
        </span>
      </div>
    </div>
  );
};

export const TrendLineChart: React.FC<{ data: TrendPoint[] }> = ({ data }) => {
  if (!data.length) {
    return (
      <p style={{ color: "var(--pg-ink-subtle)", fontSize: "0.9rem" }}>
        No session history available yet for trend analysis.
      </p>
    );
  }

  const width = 640;
  const height = 220;
  const padL = 38;
  const padR = 16;
  const padT = 18;
  const padB = 34;
  const plotW = width - padL - padR;
  const plotH = height - padT - padB;

  const points = data.map((pt, idx) => {
    const x =
      data.length === 1
        ? padL + plotW / 2
        : padL + (idx / (data.length - 1)) * plotW;
    const yAtt = padT + plotH * (1 - Math.min(100, pt.attendance_rate) / 100);
    const yFlag = padT + plotH * (1 - Math.min(100, pt.flag_rate) / 100);
    return { ...pt, x, yAtt, yFlag };
  });

  const attPath = points.map((p, i) => `${i === 0 ? "M" : "L"} ${p.x} ${p.yAtt}`).join(" ");
  const flagPath = points.map((p, i) => `${i === 0 ? "M" : "L"} ${p.x} ${p.yFlag}`).join(" ");

  return (
    <div>
      <svg
        viewBox={`0 0 ${width} ${height}`}
        style={{ width: "100%", height: "auto", display: "block" }}
        role="img"
        aria-label="Attendance verification and proxy flag trend chart"
      >
        {[0, 50, 100].map((pct) => {
          const y = padT + plotH * (1 - pct / 100);
          return (
            <g key={pct}>
              <line
                x1={padL}
                y1={y}
                x2={width - padR}
                y2={y}
                stroke="var(--pg-border)"
                strokeDasharray="3 3"
              />
              <text
                x={padL - 8}
                y={y + 4}
                textAnchor="end"
                fontSize="10"
                fill="var(--pg-ink-subtle)"
              >
                {pct}%
              </text>
            </g>
          );
        })}

        <path d={attPath} fill="none" stroke="var(--pg-teal)" strokeWidth="2.5" />
        <path d={flagPath} fill="none" stroke="var(--pg-amber)" strokeWidth="2.2" strokeDasharray="5 4" />

        {points.map((p) => (
          <g key={p.session_id}>
            <circle cx={p.x} cy={p.yAtt} r="4.5" fill="var(--pg-teal)" stroke="var(--pg-surface)" strokeWidth="1.5">
              <title>{`${p.course_code} (${p.label}): ${p.attendance_rate}% verified`}</title>
            </circle>
            <circle cx={p.x} cy={p.yFlag} r="4" fill="var(--pg-amber)" stroke="var(--pg-surface)" strokeWidth="1.5">
              <title>{`${p.course_code} (${p.label}): ${p.flag_rate}% flagged`}</title>
            </circle>
            <text
              x={p.x}
              y={height - 10}
              textAnchor="middle"
              fontSize="10"
              fill="var(--pg-ink-muted)"
            >
              {p.course_code}
            </text>
          </g>
        ))}
      </svg>

      <div
        style={{
          display: "flex",
          gap: 18,
          marginTop: 8,
          fontSize: "0.82rem",
          color: "var(--pg-ink-muted)",
        }}
      >
        <span style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
          <span style={{ width: 14, height: 3, background: "var(--pg-teal)" }} />
          Verified match rate
        </span>
        <span style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
          <span style={{ width: 14, height: 3, background: "var(--pg-amber)" }} />
          Flagged rate
        </span>
      </div>
    </div>
  );
};
