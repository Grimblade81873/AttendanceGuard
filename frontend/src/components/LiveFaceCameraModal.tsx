import React, { useEffect, useRef, useState } from "react";
import { AlertTriangle, Camera, RefreshCw, ScanFace, X } from "lucide-react";

interface LiveFaceCameraModalProps {
  open: boolean;
  onClose: () => void;
  onCaptureFile: (file: File) => Promise<void>;
  mergeMode?: boolean;
}

export const LiveFaceCameraModal: React.FC<LiveFaceCameraModalProps> = ({
  open,
  onClose,
  onCaptureFile,
  mergeMode = false,
}) => {
  const videoRef = useRef<HTMLVideoElement>(null);
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const streamRef = useRef<MediaStream | null>(null);

  const [cameraReady, setCameraReady] = useState(false);
  const [cameraError, setCameraError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const stopStream = () => {
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((t) => t.stop());
      streamRef.current = null;
    }
    setCameraReady(false);
  };

  const startCamera = async () => {
    setCameraError(null);
    stopStream();
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      setCameraError("Browser camera access is not available in this context.");
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: "environment", width: { ideal: 1920 }, height: { ideal: 1080 } },
        audio: false,
      });
      streamRef.current = stream;
      if (videoRef.current) {
        videoRef.current.srcObject = stream;
        await videoRef.current.play();
      }
      setCameraReady(true);
    } catch {
      setCameraError(
        "No live webcam permission or camera device detected. You can connect an RTSP/HTTP CCTV feed under Cameras and CCTV, or upload a photo."
      );
    }
  };

  useEffect(() => {
    if (open) {
      startCamera();
    } else {
      stopStream();
    }
    return () => stopStream();
  }, [open]);

  const handleSnapshot = async () => {
    if (!videoRef.current || !canvasRef.current) return;
    const video = videoRef.current;
    const canvas = canvasRef.current;
    canvas.width = video.videoWidth || 1280;
    canvas.height = video.videoHeight || 720;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    ctx.drawImage(video, 0, 0, canvas.width, canvas.height);

    setSubmitting(true);
    try {
      const blob = await new Promise<Blob | null>((resolve) =>
        canvas.toBlob(resolve, "image/jpeg", 0.92)
      );
      if (!blob) throw new Error("Failed to capture frame from camera.");
      const file = new File([blob], `live_camera_${Date.now()}.jpg`, { type: "image/jpeg" });
      await onCaptureFile(file);
      stopStream();
      onClose();
    } finally {
      setSubmitting(false);
    }
  };

  if (!open) return null;

  return (
    <div className="pg-modal-backdrop" role="dialog" aria-modal="true" aria-labelledby="live-cam-title">
      <div className="pg-modal" style={{ maxWidth: 680 }}>
        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 14 }}>
          <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
            <ScanFace size={20} color="var(--pg-primary)" aria-hidden="true" />
            <h2 id="live-cam-title" style={{ fontSize: "1.22rem" }}>
              {mergeMode ? "Live camera retake capture" : "Live facial recognition camera"}
            </h2>
          </div>
          <button
            type="button"
            className="pg-btn pg-btn-ghost pg-btn-sm"
            onClick={() => {
              stopStream();
              onClose();
            }}
            aria-label="Close live camera"
          >
            <X size={18} />
          </button>
        </div>

        <p style={{ margin: "0 0 12px", fontSize: "0.88rem", color: "var(--pg-ink-muted)" }}>
          Hold the classroom camera slightly above eye level so flat-floor back tables stay visible
          above front seats.
        </p>

        <div
          style={{
            position: "relative",
            background: "#0E1116",
            borderRadius: 8,
            overflow: "hidden",
            minHeight: 280,
            display: "grid",
            placeItems: "center",
          }}
        >
          <video
            ref={videoRef}
            playsInline
            muted
            style={{
              width: "100%",
              height: "auto",
              display: cameraReady ? "block" : "none",
            }}
          />
          {cameraReady && (
            <div
              aria-hidden="true"
              style={{
                position: "absolute",
                inset: "12% 8%",
                border: "2px dashed rgba(97, 168, 255, 0.7)",
                borderRadius: 8,
                pointerEvents: "none",
              }}
            />
          )}
          {!cameraReady && (
            <div style={{ padding: 24, textAlign: "center", color: "#CBD5E1", maxWidth: 420 }}>
              <AlertTriangle size={26} color="#E8A317" style={{ marginBottom: 8 }} aria-hidden="true" />
              <div style={{ fontSize: "0.9rem" }}>
                {cameraError || "Starting classroom camera stream..."}
              </div>
            </div>
          )}
        </div>

        <canvas ref={canvasRef} style={{ display: "none" }} />

        <div style={{ display: "flex", justifyContent: "space-between", gap: 10, marginTop: 16, flexWrap: "wrap" }}>
          <button type="button" className="pg-btn pg-btn-outline" onClick={startCamera}>
            <RefreshCw size={15} aria-hidden="true" />
            <span>Retry camera</span>
          </button>
          <div style={{ display: "flex", gap: 10 }}>
            <button
              type="button"
              className="pg-btn pg-btn-outline"
              onClick={() => {
                stopStream();
                onClose();
              }}
            >
              <span>Cancel</span>
            </button>
            <button
              type="button"
              className="pg-btn pg-btn-primary"
              disabled={!cameraReady || submitting}
              onClick={handleSnapshot}
            >
              <Camera size={16} aria-hidden="true" />
              <span>{submitting ? "Scanning..." : "Capture and scan faces"}</span>
            </button>
          </div>
        </div>
      </div>
    </div>
  );
};
