import React, { useEffect, useMemo, useState } from "react";
import { motion, useReducedMotion } from "framer-motion";
import { FastForward } from "lucide-react";
import { resolveApiUrl } from "../api/client";
import type { SessionDetail } from "../types/api";

interface PhotoScanStageProps {
  session: SessionDetail;
  scanningActive: boolean;
  onScanComplete: () => void;
  highlightedRoll: string | null;
  onHoverRoll: (rollNo: string | null) => void;
  onSelectRoll?: (rollNo: string) => void;
  showRetakeZones?: boolean;
}

export const PhotoScanStage: React.FC<PhotoScanStageProps> = ({
  session,
  scanningActive,
  onScanComplete,
  highlightedRoll,
  onHoverRoll,
  onSelectRoll,
  showRetakeZones = true,
}) => {
  const prefersReducedMotion = useReducedMotion();
  const [revealedCount, setRevealedCount] = useState<number>(0);
  const [sweeping, setSweeping] = useState<boolean>(false);

  const visibleFaces = useMemo(() => {
    const matched = session.student_records
      .filter((r) => r.seen_in_photo && r.bbox && r.bbox.length === 4)
      .map((r) => ({
        key: `student-${r.roll_no}`,
        rollNo: r.roll_no,
        label:
          r.category === "missed_scan"
            ? `${r.student_name} · not on Kent`
            : `${r.student_name} · ${((r.confidence ?? 0) * 100).toFixed(0)}%`,
        bbox: r.bbox as [number, number, number, number],
        kind: r.category === "missed_scan" ? ("missed" as const) : ("verified" as const),
      }));

    const unknowns = session.unknown_faces.map((u) => ({
      key: `unknown-${u.face_index}`,
      rollNo: null as string | null,
      label: "unknown",
      bbox: u.bbox,
      kind: "unknown" as const,
    }));

    const all = [...matched, ...unknowns];
    const imgW = session.image_width || 1920;
    const imgH = session.image_height || 1080;

    return all.map((face, idx) => {
      const [x1, y1] = face.bbox;
      const nearTopEdge = y1 / imgH < 0.08;
      const crowdedAbove = all.some((other, oIdx) => {
        if (oIdx === idx) return false;
        const [ox1, oy1, ox2, oy2] = other.bbox;
        const verticalDist = (y1 - oy2) / imgH;
        const horizOverlap =
          Math.abs((x1 - ox1) / imgW) < 0.18 ||
          (ox1 < x1 + (face.bbox[2] - x1) * 2.2 && ox2 > x1 - 40);
        return verticalDist > -0.04 && verticalDist < 0.14 && horizOverlap && oy1 < y1;
      });
      return {
        ...face,
        placeBelow: nearTopEdge || crowdedAbove,
      };
    });
  }, [session]);

  useEffect(() => {
    if (!scanningActive || prefersReducedMotion) {
      setSweeping(false);
      setRevealedCount(visibleFaces.length);
      if (scanningActive && prefersReducedMotion) {
        onScanComplete();
      }
      return;
    }

    setSweeping(true);
    setRevealedCount(0);

    const totalBoxes = visibleFaces.length;
    const totalDuration = 2200;
    const stepMs = totalBoxes > 0 ? Math.min(260, Math.floor(1450 / totalBoxes)) : 0;

    const timers: number[] = [];
    for (let i = 1; i <= totalBoxes; i++) {
      const t = window.setTimeout(() => {
        setRevealedCount(i);
      }, 450 + i * stepMs);
      timers.push(t);
    }

    const doneTimer = window.setTimeout(() => {
      setSweeping(false);
      setRevealedCount(totalBoxes);
      onScanComplete();
    }, totalDuration);
    timers.push(doneTimer);

    return () => {
      timers.forEach((id) => window.clearTimeout(id));
    };
  }, [scanningActive, prefersReducedMotion, visibleFaces.length, onScanComplete]);

  const handleSkip = () => {
    setSweeping(false);
    setRevealedCount(visibleFaces.length);
    onScanComplete();
  };

  const imgSrc = session.photo_url
    ? resolveApiUrl(session.photo_url)
    : session.annotated_url
    ? resolveApiUrl(session.annotated_url)
    : null;

  const imgW = session.image_width || 1920;
  const imgH = session.image_height || 1080;
  const retakeZones = showRetakeZones && !sweeping ? session.scan_quality?.retake_zones ?? [] : [];

  if (!imgSrc) {
    return null;
  }

  return (
    <div className="pg-photo-stage">
      <div className="pg-photo-wrap">
        <img
          src={imgSrc}
          alt={`Classroom photo for ${session.course_code} ${session.course_name}`}
        />

        {retakeZones.map((zone) => {
          const [nx1, ny1, nx2, ny2] = zone.bbox_norm;
          return (
            <div
              key={zone.zone_id}
              className="pg-retake-zone-box"
              style={{
                left: `${nx1 * 100}%`,
                top: `${ny1 * 100}%`,
                width: `${(nx2 - nx1) * 100}%`,
                height: `${(ny2 - ny1) * 100}%`,
              }}
              aria-hidden="true"
            >
              <span className="pg-retake-zone-tag">Retake area: {zone.label}</span>
            </div>
          );
        })}

        {sweeping && (
          <>
            <div className="pg-scan-tint" aria-hidden="true" />
            <motion.div
              className="pg-scan-line"
              initial={{ top: "0%" }}
              animate={{ top: "100%" }}
              transition={{ duration: 1.75, ease: "easeInOut" }}
              aria-hidden="true"
            />
            <button
              type="button"
              className="pg-btn pg-btn-sm"
              onClick={handleSkip}
              style={{
                position: "absolute",
                top: 12,
                right: 12,
                zIndex: 25,
                background: "rgba(22, 25, 29, 0.9)",
                color: "#F6F7F9",
                borderColor: "rgba(255,255,255,0.22)",
              }}
            >
              <FastForward size={14} aria-hidden="true" />
              <span>Skip</span>
            </button>
          </>
        )}

        {visibleFaces.slice(0, revealedCount).map((face) => {
          const [x1, y1, x2, y2] = face.bbox;
          const leftPct = (x1 / imgW) * 100;
          const topPct = (y1 / imgH) * 100;
          const widthPct = ((x2 - x1) / imgW) * 100;
          const heightPct = ((y2 - y1) / imgH) * 100;

          const isHighlighted =
            Boolean(highlightedRoll) && face.rollNo === highlightedRoll;
          const isDimmed =
            Boolean(highlightedRoll) && face.rollNo !== highlightedRoll;

          return (
            <motion.button
              key={face.key}
              type="button"
              initial={prefersReducedMotion ? false : { opacity: 0, scale: 0.92 }}
              animate={{ opacity: isDimmed ? 0.36 : 1, scale: isHighlighted ? 1.02 : 1 }}
              transition={{ duration: 0.22 }}
              className={`pg-face-box ${
                face.kind === "missed"
                  ? "missed"
                  : face.kind === "unknown"
                  ? "unknown"
                  : ""
              } ${isHighlighted ? "highlighted" : ""} ${isDimmed ? "dimmed" : ""}`}
              style={{
                left: `${leftPct}%`,
                top: `${topPct}%`,
                width: `${widthPct}%`,
                height: `${heightPct}%`,
              }}
              aria-label={face.label}
              onMouseEnter={() => face.rollNo && onHoverRoll(face.rollNo)}
              onMouseLeave={() => onHoverRoll(null)}
              onFocus={() => face.rollNo && onHoverRoll(face.rollNo)}
              onBlur={() => onHoverRoll(null)}
              onClick={() => face.rollNo && onSelectRoll?.(face.rollNo)}
            >
              <span className={`pg-face-tag ${face.placeBelow ? "below" : ""}`}>
                {face.label}
              </span>
            </motion.button>
          );
        })}
      </div>
    </div>
  );
};
