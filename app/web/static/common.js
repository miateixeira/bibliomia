(function (global) {
  const FORMATS = typeof Html5QrcodeSupportedFormats !== "undefined"
    ? [
        Html5QrcodeSupportedFormats.EAN_13,
        Html5QrcodeSupportedFormats.EAN_8,
        Html5QrcodeSupportedFormats.UPC_A,
        Html5QrcodeSupportedFormats.CODE_128,
      ]
    : [];

  function showStatus(message) {
    const el = document.getElementById("status");
    if (!el) return;
    el.textContent = message;
    el.className = "banner";
    el.classList.remove("hidden");
  }

  function showError(message) {
    const el = document.getElementById("status");
    if (!el) return;
    el.textContent = message;
    el.className = "banner error";
    el.classList.remove("hidden");
  }

  function hideStatus() {
    const el = document.getElementById("status");
    if (el) el.classList.add("hidden");
  }

  function escapeHtml(value) {
    return String(value ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function detailText(data) {
    if (!data) return null;
    if (typeof data.detail === "string") return data.detail;
    if (Array.isArray(data.detail) && data.detail.length) {
      const first = data.detail[0];
      return (first && (first.msg || first.message)) || null;
    }
    return null;
  }

  async function api(path, options = {}) {
    let response;
    try {
      response = await fetch(path, options);
    } catch (err) {
      return { ok: false, data: null, error: "Could not reach the server." };
    }
    let data = null;
    if (response.status !== 204) {
      try {
        data = await response.json();
      } catch (err) {
        data = null;
      }
    }
    if (!response.ok) {
      return {
        ok: false,
        data: data,
        error: detailText(data) || "Request failed (" + response.status + ").",
      };
    }
    return { ok: true, data: data, error: null };
  }

  function setupScanner(onDecoded) {
    const scannerDiv = document.getElementById("scanner");
    const scanButton = document.getElementById("scan-button");
    const scanHint = document.getElementById("scan-hint");
    let scanner = null;
    let scanning = false;

    if (!scannerDiv || !scanButton) {
      return { start: async () => {}, stop: async () => {} };
    }
    const secure = window.isSecureContext;
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia || !secure) {
      scanButton.textContent = "Camera unavailable (use manual entry)";
      scanButton.title = "Camera scanning requires HTTPS (e.g. Nabu Casa or HTTPS local access). Manual entry works.";
      scanButton.addEventListener("click", () => {
        showError("Camera scanning needs a secure HTTPS connection. Use manual ISBN entry below, or access Home Assistant over HTTPS/Nabu Casa.");
      }, { once: false });
      // Don't hard-disable; keep manual entry prominent. Also still allow trying on some webviews.
      // If it's just insecure context, getUserMedia is missing; nothing to start.
      return { start: async () => {}, stop: async () => {} };
    }
    scanner = new Html5Qrcode("scanner");

    async function start() {
      if (scanning) return;
      scannerDiv.classList.remove("hidden");
      scanHint.classList.remove("hidden");
      scanButton.textContent = "Stop scanning";
      try {
        await scanner.start(
          { facingMode: "environment" },
          {
            fps: 10,
            qrbox: { width: 260, height: 100 },
            formatsToSupport: FORMATS,
          },
          (decodedText) => {
            stop();
            onDecoded(decodedText);
          },
          () => {}
        );
        scanning = true;
      } catch (err) {
        scannerDiv.classList.add("hidden");
        scanHint.classList.add("hidden");
        scanButton.textContent = "Start camera scan";
        showError("Could not start the camera: " + err);
      }
    }

    async function stop() {
      if (!scanner || !scanning) return;
      try {
        await scanner.stop();
      } catch (err) {
        // best effort
      }
      scannerDiv.classList.add("hidden");
      scanHint.classList.add("hidden");
      scanButton.textContent = "Start camera scan";
      scanning = false;
    }

    scanButton.addEventListener("click", () => {
      if (scanning) {
        stop();
      } else {
        start();
      }
    });

    return { start, stop };
  }

  async function loadSummary(element) {
    if (!element) return;
    const result = await api("v1/summary");
    if (!result.ok || !result.data) return;
    const summary = result.data;
    const overdue = summary.overdue_loans || 0;
    const parts = [
      (summary.available_copies || 0) + " available",
      (summary.checked_out_copies || 0) + " checked out",
      overdue ? overdue + " overdue" : null,
    ].filter(Boolean);
    element.textContent = parts.join(" · ");
  }

  global.Bibliomia = {
    showStatus: showStatus,
    showError: showError,
    hideStatus: hideStatus,
    escapeHtml: escapeHtml,
    api: api,
    setupScanner: setupScanner,
    loadSummary: loadSummary,
  };
})(window);