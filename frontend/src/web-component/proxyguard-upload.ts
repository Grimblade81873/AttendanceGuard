/**
 * Embeddable <attendanceguard-upload session-id="..."> Web Component for Newton Portal.
 * Also registers <proxyguard-upload> as a backwards-compatible alias.
 */
class AttendanceGuardUploadElement extends HTMLElement {
  static get observedAttributes() {
    return ["session-id", "api-base", "token"];
  }

  private root: ShadowRoot;

  constructor() {
    super();
    this.root = this.attachShadow({ mode: "open" });
  }

  connectedCallback() {
    this.render();
  }

  attributeChangedCallback() {
    this.render();
  }

  private get sessionId(): string {
    return this.getAttribute("session-id") || "";
  }

  private get apiBase(): string {
    return (this.getAttribute("api-base") || "/api/v1").replace(/\/$/, "");
  }

  private get authToken(): string {
    return (
      this.getAttribute("token") ||
      localStorage.getItem("attendanceguard_token") ||
      localStorage.getItem("proxyguard_token") ||
      ""
    );
  }

  private render() {
    this.root.innerHTML = `
      <style>
        :host {
          display: block;
          font-family: Figtree, system-ui, -apple-system, sans-serif;
          color: #16191D;
          --primary: var(--pg-primary, #0673F9);
          --accent: var(--pg-accent, #0E9F8E);
        }
        .card {
          background: #FFFFFF;
          border: 1px solid #E1E5EA;
          border-left: 4px solid var(--primary);
          border-radius: 10px;
          padding: 16px;
        }
        .title {
          font-weight: 700;
          font-size: 15px;
          margin: 0 0 4px;
        }
        .sub {
          font-size: 13px;
          color: #4B5563;
          margin: 0 0 12px;
        }
        .row {
          display: flex;
          flex-wrap: wrap;
          gap: 10px;
          align-items: center;
        }
        input[type="file"] {
          max-width: 100%;
          min-width: 0;
        }
        .btn {
          background: var(--primary);
          color: #FFFFFF;
          border: none;
          border-radius: 8px;
          padding: 9px 15px;
          font-weight: 600;
          font-size: 13px;
          cursor: pointer;
        }
        .btn:disabled {
          opacity: 0.6;
          cursor: not-allowed;
        }
        .status {
          margin-top: 10px;
          font-size: 13px;
          font-weight: 500;
        }
        .ok { color: var(--accent); }
        .err { color: #E5484D; }
      </style>
      <div class="card">
        <p class="title">AttendanceGuard class photo check</p>
        <p class="sub">Session: <strong>${this.sessionId || "Not specified"}</strong></p>
        <div class="row">
          <input id="fileInput" type="file" accept="image/*" capture="environment" />
          <button id="uploadBtn" class="btn" type="button">Upload class photo</button>
        </div>
        <div id="status" class="status"></div>
      </div>
    `;

    const btn = this.root.getElementById("uploadBtn") as HTMLButtonElement | null;
    const input = this.root.getElementById("fileInput") as HTMLInputElement | null;
    const statusEl = this.root.getElementById("status");

    if (!btn || !input || !statusEl) return;

    btn.onclick = async () => {
      const file = input.files?.[0];
      if (!this.sessionId) {
        statusEl.className = "status err";
        statusEl.textContent = "Missing session-id attribute.";
        return;
      }
      if (!file) {
        statusEl.className = "status err";
        statusEl.textContent = "Choose a classroom photo first.";
        return;
      }

      btn.disabled = true;
      statusEl.className = "status";
      statusEl.textContent = "Scanning student faces...";

      try {
        const form = new FormData();
        form.append("photo", file);
        const headers: Record<string, string> = {};
        if (this.authToken) {
          headers["Authorization"] = `Bearer ${this.authToken}`;
        }
        const resp = await fetch(
          `${this.apiBase}/sessions/${encodeURIComponent(this.sessionId)}/upload`,
          { method: "POST", body: form, headers }
        );
        const data = await resp.json();
        if (!resp.ok) {
          throw new Error(data.detail || `Upload failed (${resp.status})`);
        }
        statusEl.className = "status ok";
        const readable = data.scan_quality?.readable_faces ?? data.seen_in_class_count;
        statusEl.textContent = `Scanned: ${data.seen_in_class_count} (${readable} readable) · Kent: ${data.kent_present_count} · Flagged: ${data.flagged_count}`;
        this.dispatchEvent(
          new CustomEvent("attendanceguard:uploaded", {
            detail: data,
            bubbles: true,
            composed: true,
          })
        );
      } catch (err) {
        statusEl.className = "status err";
        statusEl.textContent = err instanceof Error ? err.message : "Upload failed.";
      } finally {
        btn.disabled = false;
      }
    };
  }
}

class LegacyProxyGuardAlias extends AttendanceGuardUploadElement {}

if (!customElements.get("attendanceguard-upload")) {
  customElements.define("attendanceguard-upload", AttendanceGuardUploadElement);
}
if (!customElements.get("proxyguard-upload")) {
  customElements.define("proxyguard-upload", LegacyProxyGuardAlias);
}
