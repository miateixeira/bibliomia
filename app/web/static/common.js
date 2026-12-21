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

    function canvasToFile(canvas, mimeType, quality) {
      const type = mimeType || "image/jpeg";
      const q = quality == null ? 0.92 : quality;
      const ext = type === "image/png" ? "png" : "jpg";
      return new Promise((resolve) => {
        canvas.toBlob((blob) => {
          if (!blob) {
            resolve(null);
            return;
          }
          resolve(new File([blob], "scan." + ext, { type, lastModified: Date.now() }));
        }, type, q);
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

    function drawCropCanvas(img, crop, maxDim) {
      const sx = Math.max(0, Math.round(crop.x || 0));
      const sy = Math.max(0, Math.round(crop.y || 0));
      const sw = Math.min(img.naturalWidth - sx, Math.max(1, Math.round(crop.width || img.naturalWidth)));
      const sh = Math.min(img.naturalHeight - sy, Math.max(1, Math.round(crop.height || img.naturalHeight)));
      if (sw <= 0 || sh <= 0) return null;
      let scale = 1;
      if (maxDim) {
        scale = Math.min(1, maxDim / Math.max(sw, sh));
      }
      const cw = Math.max(1, Math.round(sw * scale));
      const ch = Math.max(1, Math.round(sh * scale));
      const canvas = document.createElement("canvas");
      canvas.width = cw;
      canvas.height = ch;
      const ctx = canvas.getContext("2d");
      if (!ctx) return null;
      ctx.drawImage(img, sx, sy, sw, sh, 0, 0, cw, ch);
      return canvas;
    }

    function computeOtsuThreshold(canvas) {
      const ctx = canvas.getContext("2d");
      if (!ctx) return 128;
      const data = ctx.getImageData(0, 0, canvas.width, canvas.height).data;
      const hist = new Array(256).fill(0);
      const total = canvas.width * canvas.height;
      for (let i = 0; i < data.length; i += 4) {
        const g = Math.round(0.299 * data[i] + 0.587 * data[i + 1] + 0.114 * data[i + 2]);
        hist[g] += 1;
      }
      let sum = 0;
      for (let i = 0; i < 256; i++) sum += i * hist[i];
      let sumB = 0;
      let weightB = 0;
      let maxVariance = -1;
      let threshold = 128;
      for (let t = 0; t < 256; t++) {
        weightB += hist[t];
        if (!weightB) continue;
        const weightF = total - weightB;
        if (!weightF) break;
        sumB += t * hist[t];
        const meanB = sumB / weightB;
        const meanF = (sum - sumB) / weightF;
        const between = weightB * weightF * (meanB - meanF) * (meanB - meanF);
        if (between > maxVariance) {
          maxVariance = between;
          threshold = t;
        }
      }
      return threshold;
    }

    function applyThreshold(canvas, threshold) {
      const ctx = canvas.getContext("2d");
      if (!ctx) return;
      const data = ctx.getImageData(0, 0, canvas.width, canvas.height);
      const pixels = data.data;
      for (let i = 0; i < pixels.length; i += 4) {
        const gray = 0.299 * pixels[i] + 0.587 * pixels[i + 1] + 0.114 * pixels[i + 2];
        const value = gray < threshold ? 0 : 255;
        pixels[i] = value;
        pixels[i + 1] = value;
        pixels[i + 2] = value;
        pixels[i + 3] = 255;
      }
      ctx.putImageData(data, 0, 0);
    }

    function channelStretchedVariant(img, crop, mode, maxDim) {
      const canvas = drawCropCanvas(img, crop, maxDim);
      if (!canvas) return Promise.resolve(null);
      const ctx = canvas.getContext("2d");
      if (!ctx) return Promise.resolve(null);
      let data;
      try {
        data = ctx.getImageData(0, 0, canvas.width, canvas.height);
      } catch (err) {
        return Promise.resolve(null);
      }
      const pixels = data.data;
      const count = canvas.width * canvas.height;
      const gray = new Uint8ClampedArray(count);
      let min = 255;
      let max = 0;
      for (let i = 0, j = 0; i < pixels.length; i += 4, j++) {
        let value;
        if (mode === "max") {
          value = Math.max(pixels[i], pixels[i + 1], pixels[i + 2]);
        } else {
          value = 0.299 * pixels[i] + 0.587 * pixels[i + 1] + 0.114 * pixels[i + 2];
        }
        const rounded = Math.round(value);
        gray[j] = rounded;
        if (rounded < min) min = rounded;
        if (rounded > max) max = rounded;
      }
      const range = Math.max(1, max - min);
      for (let i = 0, j = 0; i < pixels.length; i += 4, j++) {
        const value = Math.round(((gray[j] - min) * 255) / range);
        pixels[i] = value;
        pixels[i + 1] = value;
        pixels[i + 2] = value;
        pixels[i + 3] = 255;
      }
      ctx.putImageData(data, 0, 0);
      return canvasToFile(canvas, "image/png");
    }

    async function binarizedVariantsForCrop(img, crop, labelPrefix, maxDim) {
      const sample = drawCropCanvas(img, crop, maxDim);
      if (!sample) return [];
      const otsu = computeOtsuThreshold(sample);
      const thresholds = Array.from(new Set([
        Math.max(20, Math.round(otsu * 0.8)),
        Math.max(20, Math.round(otsu)),
        Math.min(245, Math.round(otsu * 1.25)),
      ])).filter((value) => value > 0 && value < 255);
      const out = [];
      for (const threshold of thresholds) {
        const canvas = drawCropCanvas(img, crop, maxDim);
        if (!canvas) continue;
        applyThreshold(canvas, threshold);
        const file = await canvasToFile(canvas, "image/png");
        if (file) out.push({ label: labelPrefix + " threshold " + threshold, file });
      }
      return out;
    }

    function detectBarcodeBands(img) {
      const analysisWidth = 360;
      const scale = Math.min(1, analysisWidth / Math.max(1, img.naturalWidth));
      const aw = Math.max(1, Math.round(img.naturalWidth * scale));
      const ah = Math.max(1, Math.round(img.naturalHeight * scale));
      const canvas = document.createElement("canvas");
      canvas.width = aw;
      canvas.height = ah;
      const ctx = canvas.getContext("2d");
      if (!ctx) return [];
      ctx.drawImage(img, 0, 0, aw, ah);
      let data;
      try {
        data = ctx.getImageData(0, 0, aw, ah).data;
      } catch (err) {
        return [];
      }
      const rowScores = new Array(ah).fill(0);
      for (let y = 0; y < ah; y++) {
        let transitions = 0;
        let rowStart = y * aw * 4;
        let prev = 0.299 * data[rowStart] + 0.587 * data[rowStart + 1] + 0.114 * data[rowStart + 2];
        for (let x = 1; x < aw; x++) {
          const i = rowStart + x * 4;
          const lum = 0.299 * data[i] + 0.587 * data[i + 1] + 0.114 * data[i + 2];
          if (Math.abs(lum - prev) >= 26) transitions += 1;
          prev = lum;
        }
        rowScores[y] = transitions;
      }
      const smooth = rowScores.map((_, y) => {
        let sum = 0;
        let count = 0;
        for (let d = -2; d <= 2; d++) {
          const yy = y + d;
          if (yy >= 0 && yy < ah) {
            sum += rowScores[yy];
            count += 1;
          }
        }
        return sum / count;
      });
      const maxScore = Math.max(...smooth);
      if (!Number.isFinite(maxScore) || maxScore < 6) return [];
      const threshold = Math.max(6, maxScore * 0.55);
      const runs = [];
      let start = -1;
      let last = -1;
      for (let y = 0; y < ah; y++) {
        if (smooth[y] >= threshold) {
          if (start < 0) start = y;
          last = y;
        } else if (start >= 0 && y - last > 2) {
          runs.push({ y0: start, y1: last });
          start = -1;
          last = -1;
        }
      }
      if (start >= 0) runs.push({ y0: start, y1: last });

      const bands = runs
        .filter((run) => run.y1 - run.y0 + 1 >= 3)
        .map((run) => {
          const length = run.y1 - run.y0 + 1;
          let sum = 0;
          for (let y = run.y0; y <= run.y1; y++) sum += smooth[y];
          const avg = sum / length;
          return { ...run, length, avg, score: avg * Math.sqrt(length) };
        })
        .sort((a, b) => b.score - a.score)
        .slice(0, 2);

      const bandsPx = [];
      for (const run of bands) {
        const pad = Math.max(Math.round(run.length * 0.35), Math.round(ah * 0.015));
        const y0 = Math.max(0, Math.round((run.y0 - pad) * img.naturalHeight / ah));
        const y1 = Math.min(img.naturalHeight, Math.round((run.y1 + pad) * img.naturalHeight / ah));
        if (y1 > y0) {
          bandsPx.push({ x: 0, y: y0, width: img.naturalWidth, height: y1 - y0 });
        }
      }
      return bandsPx;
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

      const fullCrop = { x: 0, y: 0, width: img.naturalWidth, height: img.naturalHeight };

      // Second pass: color-normalized/stretched grayscale variants (color casts, flat contrast).
      for (const [mode, label] of [
        ["max", "max-channel stretch"],
        ["luma", "luminance stretch"],
      ]) {
        const file = await channelStretchedVariant(img, fullCrop, mode, 2200);
        if (file) {
          const text = await tryDecode({ label, file }, ean13Formats, "");
          if (text) return { text, variant: label };
        }
      }

      // Third pass: binarized full image (helps dark backgrounds and uneven lighting).
      const fullBinary = await binarizedVariantsForCrop(img, fullCrop, "binarized full", 2200);
      for (const variant of fullBinary) {
        const text = await tryDecode(variant, ean13Formats, "");
        if (text) return { text, variant: variant.label };
      }

      // Fourth pass: detect high-transition horizontal bands (barcode area) and decode processed crops.
      const bands = detectBarcodeBands(img);
      for (let index = 0; index < bands.length; index++) {
        const bandLabel = "barcode band " + (index + 1);
        const bandVariants = await binarizedVariantsForCrop(img, bands[index], bandLabel, 2200);
        for (const variant of bandVariants) {
          const text = await tryDecode(variant, ean13Formats, "");
          if (text) return { text, variant: variant.label };
        }
        const stretched = await channelStretchedVariant(img, bands[index], "max", 2200);
        if (stretched) {
          const text = await tryDecode(
            { label: bandLabel + " max-channel stretch", file: stretched },
            ean13Formats,
            ""
          );
          if (text) return { text, variant: bandLabel + " max-channel stretch" };
        }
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
