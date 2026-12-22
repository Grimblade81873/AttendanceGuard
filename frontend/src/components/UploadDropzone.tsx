import React, { useEffect, useRef, useState } from "react";
import { Camera, FileSpreadsheet, ImageUp, Info, Upload } from "lucide-react";

interface UploadDropzoneProps {
  onUpload: (photo: File, kentCsv?: File | null) => Promise<void>;
  uploading: boolean;
  progress: number;
  disabled?: boolean;
  compact?: boolean;
  isRetakeMerge?: boolean;
  retakeLabel?: string;
}

export const UploadDropzone: React.FC<UploadDropzoneProps> = ({
  onUpload,
  uploading,
  progress,
  disabled = false,
  compact = false,
  isRetakeMerge = false,
  retakeLabel,
}) => {
  const [dragging, setDragging] = useState(false);
  const [selectedPhoto, setSelectedPhoto] = useState<File | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [kentCsv, setKentCsv] = useState<File | null>(null);
  const photoInputRef = useRef<HTMLInputElement>(null);
  const cameraInputRef = useRef<HTMLInputElement>(null);
  const csvInputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (!selectedPhoto) {
      setPreviewUrl(null);
      return;
    }
    const url = URL.createObjectURL(selectedPhoto);
    setPreviewUrl(url);
    return () => URL.revokeObjectURL(url);
  }, [selectedPhoto]);

  const handleFile = (file: File | undefined) => {
    if (!file) return;
    if (!file.type.startsWith("image/")) return;
    setSelectedPhoto(file);
  };

  const handleSubmit = async () => {
    if (!selectedPhoto || uploading || disabled) return;
    await onUpload(selectedPhoto, kentCsv);
    setSelectedPhoto(null);
    setKentCsv(null);
  };

  return (
    <div
      className={`pg-dropzone ${dragging ? "dragging" : ""}`}
      onDragOver={(e) => {
        e.preventDefault();
        if (!disabled) setDragging(true);
      }}
      onDragLeave={() => setDragging(false)}
      onDrop={(e) => {
        e.preventDefault();
        setDragging(false);
        if (!disabled) handleFile(e.dataTransfer.files?.[0]);
      }}
      style={compact ? { padding: "18px 16px" } : undefined}
    >
      <input
        ref={photoInputRef}
        type="file"
        accept="image/*"
        style={{ display: "none" }}
        onChange={(e) => handleFile(e.target.files?.[0])}
      />
      <input
        ref={cameraInputRef}
        type="file"
        accept="image/*"
        capture="environment"
        style={{ display: "none" }}
        onChange={(e) => handleFile(e.target.files?.[0])}
      />
      <input
        ref={csvInputRef}
        type="file"
        accept=".csv,text/csv"
        style={{ display: "none" }}
        onChange={(e) => setKentCsv(e.target.files?.[0] ?? null)}
      />

      {!selectedPhoto ? (
        <div style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: 12 }}>
          <div
            style={{
              width: 46,
              height: 46,
              borderRadius: 10,
              background: "var(--pg-indigo-tint)",
              color: "var(--pg-primary)",
              display: "grid",
              placeItems: "center",
            }}
          >
            <ImageUp size={22} aria-hidden="true" />
          </div>
          <div>
            <p style={{ margin: 0, fontWeight: 600 }}>
              {isRetakeMerge
                ? `Upload a retake photo${retakeLabel ? ` for ${retakeLabel}` : ""} to merge`
                : "Drag a classroom photo here, or choose from your device"}
            </p>
            <p style={{ margin: "4px 0 0", fontSize: "0.86rem", color: "var(--pg-ink-muted)" }}>
              Photos are scanned with multi-scale face detection and deleted automatically after the retention period.
            </p>
          </div>
          <div style={{ display: "flex", flexWrap: "wrap", gap: 10, justifyContent: "center" }}>
            <button
              type="button"
              className="pg-btn pg-btn-primary"
              disabled={disabled}
              onClick={() => photoInputRef.current?.click()}
            >
              <Upload size={16} aria-hidden="true" />
              <span>{isRetakeMerge ? "Upload retake photo" : "Upload class photo"}</span>
            </button>
            <button
              type="button"
              className="pg-btn pg-btn-outline"
              disabled={disabled}
              onClick={() => cameraInputRef.current?.click()}
            >
              <Camera size={16} aria-hidden="true" />
              <span>Take photo</span>
            </button>
            {!isRetakeMerge && (
              <button
                type="button"
                className="pg-btn pg-btn-ghost pg-btn-sm"
                disabled={disabled}
                onClick={() => csvInputRef.current?.click()}
              >
                <FileSpreadsheet size={15} aria-hidden="true" />
                <span>{kentCsv ? `Kent CSV: ${kentCsv.name}` : "Optional Kent CSV"}</span>
              </button>
            )}
          </div>

          {!compact && (
            <div className="pg-tips-box" style={{ width: "100%" }}>
              <div
                style={{
                  display: "flex",
                  alignItems: "center",
                  gap: 7,
                  fontWeight: 700,
                  marginBottom: 8,
                  color: "var(--pg-ink)",
                }}
              >
                <Info size={15} color="var(--pg-primary)" aria-hidden="true" />
                <span>How to take clear photos in a flat-floor classroom (same-height tables)</span>
              </div>
              <ul
                style={{
                  margin: 0,
                  paddingLeft: 18,
                  display: "grid",
                  gap: 5,
                  color: "var(--pg-ink-muted)",
                }}
              >
                <li>
                  Hold the camera slightly above eye level from the front podium and angle slightly
                  downward so front-row heads do not hide back tables.
                </li>
                <li>
                  Stand near the center aisle — or take two angled shots (left aisle + right aisle)
                  and merge them if the room is wide.
                </li>
                <li>
                  Ask back-table students to sit upright and lower laptop lids for 2 seconds so every
                  face is unobstructed.
                </li>
                <li>
                  Keep overhead classroom lights on and avoid pointing straight toward bright windows.
                </li>
              </ul>
            </div>
          )}
        </div>
      ) : (
        <div style={{ display: "flex", flexDirection: "column", gap: 14, alignItems: "center" }}>
          {previewUrl && (
            <img
              src={previewUrl}
              alt="Selected class photo preview"
              style={{
                maxHeight: compact ? 180 : 250,
                maxWidth: "100%",
                borderRadius: 8,
                border: "1px solid var(--pg-border)",
                objectFit: "contain",
              }}
            />
          )}
          <div style={{ fontSize: "0.88rem", color: "var(--pg-ink-muted)" }}>
            <strong>{selectedPhoto.name}</strong> ({(selectedPhoto.size / (1024 * 1024)).toFixed(2)} MB)
            {kentCsv ? ` · Kent CSV: ${kentCsv.name}` : ""}
          </div>

          {uploading && (
            <div style={{ width: "100%", maxWidth: 360 }}>
              <div
                style={{
                  height: 8,
                  borderRadius: 999,
                  background: "var(--pg-surface-muted)",
                  overflow: "hidden",
                }}
              >
                <div
                  style={{
                    width: `${progress}%`,
                    height: "100%",
                    background: "var(--pg-primary)",
                    transition: "width 160ms ease",
                  }}
                />
              </div>
              <div style={{ fontSize: "0.8rem", color: "var(--pg-ink-muted)", marginTop: 4 }}>
                {progress < 85
                  ? `Uploading (${progress}%)`
                  : "Scanning full frame + classroom tiles for every student face..."}
              </div>
            </div>
          )}

          <div style={{ display: "flex", flexWrap: "wrap", gap: 10 }}>
            <button
              type="button"
              className="pg-btn pg-btn-primary"
              disabled={uploading || disabled}
              onClick={handleSubmit}
            >
              <Upload size={16} aria-hidden="true" />
              <span>
                {uploading
                  ? "Analyzing faces..."
                  : isRetakeMerge
                  ? "Merge retake detections"
                  : "Run face verification"}
              </span>
            </button>
            {!isRetakeMerge && (
              <button
                type="button"
                className="pg-btn pg-btn-outline"
                disabled={uploading}
                onClick={() => csvInputRef.current?.click()}
              >
                <FileSpreadsheet size={16} aria-hidden="true" />
                <span>{kentCsv ? kentCsv.name : "Attach Kent CSV"}</span>
              </button>
            )}
            <button
              type="button"
              className="pg-btn pg-btn-ghost"
              disabled={uploading}
              onClick={() => {
                setSelectedPhoto(null);
                setKentCsv(null);
              }}
            >
              <span>Cancel</span>
            </button>
          </div>
        </div>
      )}
    </div>
  );
};
