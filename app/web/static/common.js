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

  const FORMATS_EAN13 = typeof Html5QrcodeSupportedFormats !== "undefined"
    ? [Html5QrcodeSupportedFormats.EAN_13]
    : [];

  function isPlausibleIsbnBarcode(value) {
    const compact = String(value ?? "")
      .replace(/[\s-]/g, "")
      .toUpperCase()
      .replace(/^ISBN(?:-1[03])?:?/, "");
    return /^\d{9}[\dX]$/.test(compact) || /^\d{13}$/.test(compact);
  }

  function setupScanner(onDecoded, options) {
    options = options || {};
    const scannerDiv = document.getElementById(options.scannerId || "scanner");
    const scanButton = document.getElementById(options.buttonId || "scan-button");
    const scanHint = document.getElementById(options.hintId || "scan-hint");
    const diagnosticsEl = document.getElementById(options.diagnosticsId || "scan-diagnostics");
    const statusEl = document.getElementById(options.statusId || "status");
    let scanner = null;
    let scanning = false;
    let lastIgnoredAt = 0;
    let lastRejectedNotice = null;

    function setScanStatus(message) {
      if (!statusEl) return;
      statusEl.textContent = message;
      statusEl.className = "banner";
      statusEl.classList.remove("hidden");
    }

    function setScanError(message) {
      if (!statusEl) return;
      statusEl.textContent = message;
      statusEl.className = "banner error";
      statusEl.classList.remove("hidden");
    }

    function clearScanStatus() {
      if (statusEl) statusEl.classList.add("hidden");
    }

    const diagnostics = {
      secureContext: !!window.isSecureContext,
      mediaDevices: !!(navigator.mediaDevices && navigator.mediaDevices.getUserMedia),
      html5qrcode: typeof Html5Qrcode !== "undefined",
      mode: "none",
      permission: "unknown",
      lastAttempt: null,
      lastError: null,
      lastDecoded: null,
      lastDecodedAt: null,
      lastRejected: null,
      attempts: 0,
    };

    function updateDiagnostics() {
      if (!diagnosticsEl) return;
      diagnosticsEl.replaceChildren();
      const lines = [
        ["Mode", diagnostics.mode],
        ["Secure context (live camera)", diagnostics.secureContext ? "yes" : "no"],
        ["Camera API available", diagnostics.mediaDevices ? "yes" : "no"],
        ["Decoder loaded", diagnostics.html5qrcode ? "yes" : "no"],
        ["Camera permission", diagnostics.permission],
        ["Photo decode attempts", String(diagnostics.attempts)],
        ["Last attempt", diagnostics.lastAttempt || "none"],
        ["Last error", diagnostics.lastError || "none"],
        ["Last decoded value", diagnostics.lastDecoded || "none"],
        ["Last ignored/rejected barcode", diagnostics.lastRejected || "none"],
      ];
      const list = document.createElement("dl");
      list.className = "diagnostics-list";
      for (const [label, value] of lines) {
        const dt = document.createElement("dt");
        dt.textContent = label;
        const dd = document.createElement("dd");
        dd.textContent = value;
        list.appendChild(dt);
        list.appendChild(dd);
      }
      diagnosticsEl.appendChild(list);
    }

    const copyDiagnosticsButton = document.getElementById(options.copyDiagnosticsButtonId || "copy-scan-diagnostics");
    if (copyDiagnosticsButton) {
      copyDiagnosticsButton.addEventListener("click", async () => {
        const payload = JSON.stringify(diagnostics, null, 2);
        try {
          await navigator.clipboard.writeText(payload);
          copyDiagnosticsButton.textContent = "Copied";
          setTimeout(() => { copyDiagnosticsButton.textContent = "Copy diagnostics"; }, 1500);
        } catch (err) {
          diagnostics.lastError = "Clipboard unavailable: " + String(err);
          updateDiagnostics();
        }
      });
    }

    function refreshPermission() {
      if (!navigator.permissions || !navigator.permissions.query) return;
      try {
        navigator.permissions.query({ name: "camera" }).then((status) => {
          diagnostics.permission = status.state || "unknown";
          updateDiagnostics();
        }).catch(() => {});
      } catch (err) {
        // best effort
      }
    }

    if (!scannerDiv || !scanButton) {
      return {
        start: async () => {},
        stop: async () => {},
        getDiagnostics: () => ({ ...diagnostics }),
      };
    }

    const canLiveScan = !!(diagnostics.secureContext && diagnostics.mediaDevices && diagnostics.html5qrcode);
    diagnostics.mode = canLiveScan ? "live camera" : "photo capture";
    refreshPermission();
    updateDiagnostics();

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

    function loadImage(file) {
      return new Promise((resolve, reject) => {
        const url = URL.createObjectURL(file);
        const img = new Image();
        img.onload = () => {
          URL.revokeObjectURL(url);
          resolve(img);
        };
        img.onerror = () => {
          URL.revokeObjectURL(url);
          reject(new Error("Could not load image."));
        };
        img.src = url;
      });
    }

    function canvasToFile(canvas) {
      return new Promise((resolve) => {
        canvas.toBlob((blob) => {
          if (!blob) {
            resolve(null);
            return;
          }
          resolve(new File([blob], "scan.jpg", { type: "image/jpeg", lastModified: Date.now() }));
        }, "image/jpeg", 0.92);
      });
    }

    function makeVariant(img, spec) {
      const scale = spec.scale || 1;
      const normalizedRotate = spec.rotate || 0;
      let width = Math.max(1, Math.round(img.naturalWidth * scale));
      let height = Math.max(1, Math.round(img.naturalHeight * scale));
      if (normalizedRotate === 90 || normalizedRotate === 270) {
        [width, height] = [height, width];
      }
      const canvas = document.createElement("canvas");
      canvas.width = width;
      canvas.height = height;
      const ctx = canvas.getContext("2d");
      if (!ctx) return Promise.resolve(null);
      ctx.translate(width / 2, height / 2);
      ctx.rotate((normalizedRotate * Math.PI) / 180);
      const drawW = Math.max(1, Math.round(img.naturalWidth * scale));
      const drawH = Math.max(1, Math.round(img.naturalHeight * scale));
      ctx.drawImage(img, -drawW / 2, -drawH / 2, drawW, drawH);
      if (spec.grayscale) {
        ctx.setTransform(1, 0, 0, 1, 0, 0);
        const data = ctx.getImageData(0, 0, width, height);
        const pixels = data.data;
        const contrast = spec.contrast || 1;
        for (let i = 0; i < pixels.length; i += 4) {
          let gray = 0.299 * pixels[i] + 0.587 * pixels[i + 1] + 0.114 * pixels[i + 2];
          gray = (gray - 128) * contrast + 128;
          gray = Math.max(0, Math.min(255, gray));
          pixels[i] = gray;
          pixels[i + 1] = gray;
          pixels[i + 2] = gray;
        }
        ctx.putImageData(data, 0, 0);
      }
      return canvasToFile(canvas);
    }

    async function decodeFileWithFormats(file, formats) {
      if (typeof Html5Qrcode === "undefined") {
        throw new Error("Barcode decoder is not loaded.");
      }
      const attempt = new Html5Qrcode(fileScannerHost.id, { formatsToSupport: formats, verbose: false });
      try {
        return await attempt.scanFile(file, false);
      } finally {
        try { attempt.clear(); } catch (err) { /* best effort */ }
      }
    }

    async function decodePhotoWithVariants(file) {
      const maxDim = 2200;
      const img = await loadImage(file);
      const baseScale = Math.min(1, maxDim / Math.max(img.naturalWidth, img.naturalHeight));
      const variants = [
        { label: "original", file },
      ];
      const pushVariant = async (label, spec) => {
        const variant = await makeVariant(img, spec);
        if (variant) variants.push({ label, file: variant });
      };
      if (baseScale < 1) {
        await pushVariant("downscaled", { scale: baseScale });
      }
      await pushVariant("grayscale+contrast", { scale: baseScale, grayscale: true, contrast: 1.6 });
      await pushVariant("rotate 90 grayscale", { scale: baseScale, rotate: 90, grayscale: true, contrast: 1.4 });
      await pushVariant("rotate 270 grayscale", { scale: baseScale, rotate: 270, grayscale: true, contrast: 1.4 });
      await pushVariant("rotate 180 grayscale", { scale: baseScale, rotate: 180, grayscale: true, contrast: 1.4 });

      const ean13Formats = FORMATS_EAN13.length ? FORMATS_EAN13 : FORMATS;
      let lastError = null;
      let rejected = null;

      async function tryDecode(variant, formats, labelSuffix) {
        diagnostics.attempts += 1;
        diagnostics.lastAttempt = variant.label + labelSuffix;
        updateDiagnostics();
        try {
          const text = await decodeFileWithFormats(variant.file, formats);
          if (isPlausibleIsbnBarcode(text)) {
            diagnostics.lastError = null;
            return text;
          }
          rejected = text;
          diagnostics.lastRejected = text;
          diagnostics.lastError = null;
          updateDiagnostics();
          return null;
        } catch (err) {
          lastError = err;
          return null;
        }
      }

      // First pass: ISBN barcodes are EAN-13. Ignoring other formats avoids locking onto
      // the short 5-digit price/add-on barcode printed next to the ISBN.
      for (const variant of variants) {
        const text = await tryDecode(variant, ean13Formats, " (EAN-13)");
        if (text) return { text, variant: variant.label };
      }

      // Fallback pass on the main image variants to detect non-ISBN barcodes for guidance.
      for (const variant of variants.slice(0, 2)) {
        const text = await tryDecode(variant, FORMATS, " (fallback formats)");
        if (text) return { text, variant: variant.label };
      }

      if (rejected) {
        diagnostics.lastError = "Only non-ISBN barcode detected: " + rejected;
        updateDiagnostics();
        const error = new Error("Only a non-ISBN barcode was detected.");
        error.code = "NON_ISBN";
        error.value = rejected;
        throw error;
      }
      diagnostics.lastError = lastError ? String(lastError.message || lastError) : "No barcode found.";
      updateDiagnostics();
      throw lastError || new Error("No barcode found.");
    }

    async function scanPhotoFile(file) {
      if (!file) return;
      clearScanStatus();
      setScanStatus("Scanning photo...");
      scanButton.disabled = true;
      diagnostics.attempts = 0;
      diagnostics.lastError = null;
      diagnostics.lastAttempt = null;
      diagnostics.lastRejected = null;
      updateDiagnostics();
      try {
        const decoded = await decodePhotoWithVariants(file);
        const decodedText = decoded.text;
        diagnostics.lastAttempt = decoded.variant;
        diagnostics.lastDecoded = decodedText;
        diagnostics.lastDecodedAt = new Date().toISOString();
        updateDiagnostics();
        clearScanStatus();
        onDecoded(decodedText);
      } catch (err) {
        updateDiagnostics();
        if (err && err.code === "NON_ISBN") {
          setScanError(
            "Only a shorter non-ISBN barcode was detected (" + err.value
            + "). Frame the longer ISBN barcode and try again, or enter the ISBN manually."
          );
        } else {
          setScanError("Could not read a barcode from that photo. Try again with the barcode clearly in frame, or enter the ISBN manually.");
        }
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
      clearScanStatus();
      scannerDiv.classList.remove("hidden");
      if (scanHint) {
        scanHint.classList.remove("hidden");
        scanHint.textContent = "Center the longer ISBN barcode inside the frame (ignore the short add-on barcode).";
      }
      scanButton.textContent = "Stop scanning";
      scanning = true;
      try {
        await scanner.start(
          { facingMode: "environment" },
          {
            fps: 10,
            qrbox: (viewfinderWidth, viewfinderHeight) => {
              const width = Math.max(120, Math.floor(viewfinderWidth * 0.9));
              const height = Math.max(60, Math.floor(Math.min(viewfinderHeight * 0.35, width * 0.35)));
              return {
                width: Math.min(width, viewfinderWidth),
                height: Math.min(height, viewfinderHeight),
              };
            },
            formatsToSupport: FORMATS_EAN13.length ? FORMATS_EAN13 : FORMATS,
          },
          (decodedText) => {
            diagnostics.lastDecoded = decodedText;
            diagnostics.lastDecodedAt = new Date().toISOString();
            if (!isPlausibleIsbnBarcode(decodedText)) {
              diagnostics.lastRejected = decodedText;
              diagnostics.lastAttempt = "live camera (ignored non-ISBN)";
              diagnostics.lastError = "Ignored non-ISBN barcode: " + decodedText;
              updateDiagnostics();
              const now = Date.now();
              if (now - lastIgnoredAt > 1500 || lastRejectedNotice !== decodedText) {
                lastIgnoredAt = now;
                lastRejectedNotice = decodedText;
                setScanStatus(
                  "Ignored a shorter non-ISBN barcode (" + decodedText
                  + "). Keep the longer ISBN barcode in the frame."
                );
              }
              return;
            }
            diagnostics.lastError = null;
            diagnostics.lastAttempt = "live camera";
            updateDiagnostics();
            clearScanStatus();
            stopLive();
            onDecoded(decodedText);
          },
          () => {}
        );
      } catch (err) {
        scanning = false;
        scannerDiv.classList.add("hidden");
        if (scanHint) scanHint.classList.add("hidden");
        scanButton.textContent = "Scan barcode";
        diagnostics.lastError = String(err && err.message ? err.message : err);
        diagnostics.lastAttempt = "live camera";
        updateDiagnostics();
        setScanError("Could not start the camera: " + err);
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
      return {
        start: startLive,
        stop: stopLive,
        getDiagnostics: () => ({ ...diagnostics }),
      };
    }

    // Plain-HTTP fallback: single button opens native camera/photo capture.
    scanButton.textContent = "Scan barcode";
    scanButton.addEventListener("click", () => {
      fileInput.click();
    });
    return {
      start: async () => fileInput.click(),
      stop: async () => {},
      getDiagnostics: () => ({ ...diagnostics }),
    };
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
      return { role: "guest", can_browse: true, can_checkout: true, can_return: true, can_add_copy: false, can_manage_locations: false, can_manage_copies: false };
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
    isPlausibleIsbnBarcode: isPlausibleIsbnBarcode,
    loadSummary: loadSummary,
    loadAccess: loadAccess,
    applyAccess: applyAccess,
    initAccess: initAccess,
    openSheet: openSheet,
    closeSheet: closeSheet,
    wireSheet: wireSheet,
  };
})(window);
