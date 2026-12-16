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

  function setupScanner(onDecoded, options) {
    options = options || {};
    const scannerDiv = document.getElementById(options.scannerId || "scanner");
    const scanButton = document.getElementById(options.buttonId || "scan-button");
    const scanHint = document.getElementById(options.hintId || "scan-hint");
    let scanner = null;
    let scanning = false;

    if (!scannerDiv || !scanButton) {
      return { start: async () => {}, stop: async () => {} };
    }

    const canLiveScan = !!(window.isSecureContext && navigator.mediaDevices && navigator.mediaDevices.getUserMedia && typeof Html5Qrcode !== "undefined");

    // Fallback for plain HTTP (no getUserMedia secure context): take a still photo and decode it locally.
    const fileInput = document.createElement("input");
    fileInput.type = "file";
    fileInput.accept = "image/*";
    fileInput.setAttribute("capture", "environment");
    fileInput.className = "hidden";
    fileInput.style.display = "none";
    scanButton.insertAdjacentElement("afterend", fileInput);

    const fileScannerHost = document.createElement("div");
    fileScannerHost.id = (options.scannerId || "scanner") + "-file-host";
    fileScannerHost.className = "hidden";
    fileScannerHost.style.display = "none";
    scannerDiv.insertAdjacentElement("afterend", fileScannerHost);

    async function scanPhotoFile(file) {
      if (!file) return;
      hideStatus();
      showStatus("Scanning photo...");
      scanButton.disabled = true;
      try {
        const fileScanner = new Html5Qrcode(fileScannerHost.id, { formatsToSupport: FORMATS, verbose: false });
        const decodedText = await fileScanner.scanFile(file, false);
        try { fileScanner.clear(); } catch (err) { /* best effort */ }
        hideStatus();
        onDecoded(decodedText);
      } catch (err) {
        hideStatus();
        showError("Could not read a barcode from that photo. Try again with the barcode clearly in frame, or enter the ISBN manually.");
      } finally {
        scanButton.disabled = false;
        fileInput.value = "";
      }
    }

    fileInput.addEventListener("change", () => {
      const file = fileInput.files && fileInput.files[0];
      if (file) scanPhotoFile(file);
    });

    async function startLive() {
      if (scanning) return;
      scannerDiv.classList.remove("hidden");
      if (scanHint) { scanHint.classList.remove("hidden"); scanHint.textContent = "Point the barcode inside the frame."; }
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
            stopLive();
            onDecoded(decodedText);
          },
          () => {}
        );
        scanning = true;
      } catch (err) {
        scannerDiv.classList.add("hidden");
        if (scanHint) scanHint.classList.add("hidden");
        scanButton.textContent = "Scan barcode";
        showError("Could not start the camera: " + err);
      }
    }

    async function stopLive() {
      if (!scanner || !scanning) return;
      try {
        await scanner.stop();
      } catch (err) {
        // best effort
      }
      scannerDiv.classList.add("hidden");
      if (scanHint) scanHint.classList.add("hidden");
      scanButton.textContent = "Scan barcode";
      scanning = false;
    }

    if (canLiveScan) {
      scanner = new Html5Qrcode(scannerDiv.id || "scanner");
      scanButton.textContent = "Scan barcode";
      scanButton.addEventListener("click", () => {
        if (scanning) {
          stopLive();
        } else {
          startLive();
        }
      });
      return { start: startLive, stop: stopLive };
    }

    // Plain-HTTP fallback: single button opens native camera/photo capture.
    scanButton.textContent = "Scan barcode";
    scanButton.addEventListener("click", () => {
      fileInput.click();
    });
    return { start: async () => fileInput.click(), stop: async () => {} };
  }

  async function loadSummary(element) {
    if (!element) return;
    const result = await api("v1/summary");
    if (!result.ok || !result.data) return;
    const summary = result.data;
    const total = summary.copies || 0;
    element.textContent = total + (total === 1 ? " book" : " books") + " in the library";
  }

  async function loadAccess() {
    const result = await api("v1/access");
    if (!result.ok || !result.data) {
      // Safe default: assume guest/limited.
      return { role: "guest", can_browse: true, can_checkout: true, can_return: true, can_add_copy: false, can_manage_locations: false };
    }
    return result.data;
  }

  function applyAccess(access) {
    const nav = document.getElementById("main-nav");
    if (nav) {
      const current = nav.dataset.page;
      nav.querySelectorAll("[data-page]").forEach((link) => {
        const page = link.dataset.page;
        link.classList.toggle("active", page === current);
      });
      nav.querySelectorAll("[data-admin-only]").forEach((el) => {
        const page = el.dataset.page;
        const allowed = (page === "add" && access.can_add_copy) || (page === "locations" && access.can_manage_locations);
        el.classList.toggle("hidden", !allowed);
        el.setAttribute("aria-hidden", allowed ? "false" : "true");
        if (!allowed) el.tabIndex = -1;
      });
    }
    // Generic data-access attributes
    document.querySelectorAll("[data-requires]").forEach((el) => {
      const key = el.dataset.requires;
      const allowed = !!access[key];
      el.classList.toggle("hidden", !allowed);
    });
    document.body.dataset.role = access.role || "guest";
    return access;
  }

  async function initAccess() {
    // Safe default until server confirms role.
    if (!document.body.dataset.role) document.body.dataset.role = "guest";
    const access = await loadAccess();
    applyAccess(access);
    return access;
  }

  function openSheet(id) {
    const sheet = document.getElementById(id);
    if (!sheet) return;
    sheet.classList.remove("hidden");
    sheet.setAttribute("aria-hidden", "false");
    document.body.classList.add("sheet-open");
  }

  function closeSheet(id) {
    const sheet = document.getElementById(id);
    if (!sheet) return;
    sheet.classList.add("hidden");
    sheet.setAttribute("aria-hidden", "true");
    if (!document.querySelector(".sheet:not(.hidden)")) {
      document.body.classList.remove("sheet-open");
    }
  }

  function wireSheet(id) {
    const sheet = document.getElementById(id);
    if (!sheet) return;
    sheet.querySelectorAll("[data-close-sheet]").forEach((btn) => {
      btn.addEventListener("click", () => closeSheet(id));
    });
    const backdrop = sheet.querySelector(".sheet-backdrop");
    if (backdrop) backdrop.addEventListener("click", () => closeSheet(id));
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && !sheet.classList.contains("hidden")) closeSheet(id);
    });
  }

  global.Bibliomia = {
    showStatus: showStatus,
    showError: showError,
    hideStatus: hideStatus,
    escapeHtml: escapeHtml,
    api: api,
    setupScanner: setupScanner,
    loadSummary: loadSummary,
    loadAccess: loadAccess,
    applyAccess: applyAccess,
    initAccess: initAccess,
    openSheet: openSheet,
    closeSheet: closeSheet,
    wireSheet: wireSheet,
  };
})(window);
