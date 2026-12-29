(function (global) {
  let coverChoiceGroup = 0;
  const sheetReturnFocus = new Map();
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

    let zxingConfigured = false;
    let nativeDetector = null;
    let nativeDetectorChecked = false;
    let photoDeadline = 0;
    let lastPhotoRejected = null;

    const diagnostics = {
      secureContext: !!window.isSecureContext,
      mediaDevices: !!(navigator.mediaDevices && navigator.mediaDevices.getUserMedia),
      html5qrcode: typeof Html5Qrcode !== "undefined",
      nativeDetector: typeof global.BarcodeDetector !== "undefined",
      zxingWasm: !!(global.ZXingWASM && typeof global.ZXingWASM.readBarcodes === "function"),
      mode: "none",
      permission: "unknown",
      lastAttempt: null,
      lastError: null,
      lastDecoded: null,
      lastDecodedAt: null,
      lastRejected: null,
      attempts: 0,
      attemptLog: [],
    };

    function updateDiagnostics() {
      if (!diagnosticsEl) return;
      diagnosticsEl.replaceChildren();
      const photoDecoders = [
        diagnostics.nativeDetector ? "native BarcodeDetector" : null,
        diagnostics.zxingWasm ? "zxing-wasm" : null,
      ].filter(Boolean).join(" + ") || "none";
      const lines = [
        ["Mode", diagnostics.mode],
        ["Secure context (live camera)", diagnostics.secureContext ? "yes" : "no"],
        ["Camera API available", diagnostics.mediaDevices ? "yes" : "no"],
        ["Live scanner loaded", diagnostics.html5qrcode ? "yes" : "no"],
        ["Photo decoders", photoDecoders],
        ["Camera permission", diagnostics.permission],
        ["Photo decode attempts", String(diagnostics.attempts)],
        ["Attempt timings", diagnostics.attemptLog.length ? diagnostics.attemptLog.slice(-10).join("; ") : "none"],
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

    function makeScaledCanvas(img, maxDim) {
      const scale = Math.min(1, maxDim / Math.max(1, img.naturalWidth, img.naturalHeight));
      const width = Math.max(1, Math.round(img.naturalWidth * scale));
      const height = Math.max(1, Math.round(img.naturalHeight * scale));
      const canvas = document.createElement("canvas");
      canvas.width = width;
      canvas.height = height;
      const ctx = canvas.getContext("2d");
      if (!ctx) return null;
      ctx.imageSmoothingEnabled = true;
      if ("imageSmoothingQuality" in ctx) ctx.imageSmoothingQuality = "high";
      ctx.drawImage(img, 0, 0, width, height);
      return canvas;
    }

    function canvasImageData(canvas) {
      const ctx = canvas.getContext("2d");
      if (!ctx) return null;
      try {
        return ctx.getImageData(0, 0, canvas.width, canvas.height);
      } catch (err) {
        return null;
      }
    }

    function cloneImageData(imageData) {
      return new ImageData(new Uint8ClampedArray(imageData.data), imageData.width, imageData.height);
    }

    function ensureZXingWasm() {
      const lib = global.ZXingWASM;
      if (!lib || typeof lib.readBarcodes !== "function") return false;
      if (!zxingConfigured && typeof lib.prepareZXingModule === "function") {
        const script = document.querySelector('script[src*="zxing-wasm-reader.js"]');
        const base = script ? new URL(".", script.src).href : new URL("static/vendor/", document.baseURI).href;
        lib.prepareZXingModule({
          overrides: {
            locateFile: (path, prefix) => (path.endsWith(".wasm") ? base + path : prefix + path),
          },
        });
        zxingConfigured = true;
      }
      return true;
    }

    function outOfTime() {
      return photoDeadline > 0 && performance.now() > photoDeadline;
    }

    async function decodeWithNativeDetector(canvas, label) {
      const Detector = global.BarcodeDetector;
      if (typeof Detector === "undefined") return null;
      try {
        if (!nativeDetectorChecked) {
          nativeDetectorChecked = true;
          if (typeof Detector.getSupportedFormats === "function") {
            const supported = await Detector.getSupportedFormats();
            if (!supported || !supported.includes("ean_13")) {
              nativeDetector = null;
              diagnostics.nativeDetector = false;
              return null;
            }
          }
          nativeDetector = new Detector({ formats: ["ean_13"] });
        }
        if (!nativeDetector) return null;
        diagnostics.attempts += 1;
        diagnostics.lastAttempt = label;
        const t0 = performance.now();
        const results = await nativeDetector.detect(canvas);
        const ms = Math.round(performance.now() - t0);
        diagnostics.attemptLog.push(label + " " + ms + "ms");
        if (diagnostics.attemptLog.length > 20) diagnostics.attemptLog.shift();
        diagnostics.lastAttempt = label + " (" + ms + "ms)";
        updateDiagnostics();
        for (const result of results || []) {
          const text = String(result.rawValue || "");
          if (isPlausibleIsbnBarcode(text)) return text;
          if (text) {
            lastPhotoRejected = text;
            diagnostics.lastRejected = text;
          }
        }
      } catch (err) {
        diagnostics.lastError = "Native detector error: " + String(err && err.message ? err.message : err);
        nativeDetector = null;
      }
      return null;
    }

    async function decodeWithZXingWasm(imageData, label, options) {
      options = options || {};
      if (!ensureZXingWasm()) {
        diagnostics.lastError = "ZXing WASM decoder is not loaded.";
        updateDiagnostics();
        return null;
      }
      if (outOfTime()) return null;
      diagnostics.attempts += 1;
      diagnostics.lastAttempt = label;
      const t0 = performance.now();
      let results = [];
      try {
        results = await global.ZXingWASM.readBarcodes(imageData, {
          formats: options.formats || ["EAN13"],
          maxNumberOfSymbols: 1,
          tryHarder: !!options.tryHarder,
          tryRotate: true,
          tryInvert: true,
          eanAddOnSymbol: "Ignore",
          binarizer: options.binarizer || "LocalAverage",
        });
      } catch (err) {
        diagnostics.lastError = String(err && err.message ? err.message : err);
      }
      const ms = Math.round(performance.now() - t0);
      diagnostics.attemptLog.push(label + " " + ms + "ms");
      if (diagnostics.attemptLog.length > 20) diagnostics.attemptLog.shift();
      diagnostics.lastAttempt = label + " (" + ms + "ms)";
      updateDiagnostics();
      for (const result of results || []) {
        if (!result || !result.isValid) continue;
        const text = String(result.text || "");
        if (isPlausibleIsbnBarcode(text)) return text;
        if (text) {
          lastPhotoRejected = text;
          diagnostics.lastRejected = text;
        }
      }
      return null;
    }

    function stretchImageData(imageData, mode) {
      const out = cloneImageData(imageData);
      const pixels = out.data;
      const count = out.width * out.height;
      const gray = new Uint8ClampedArray(count);
      let min = 255;
      let max = 0;
      for (let i = 0, j = 0; i < pixels.length; i += 4, j++) {
        const value = mode === "max"
          ? Math.max(pixels[i], pixels[i + 1], pixels[i + 2])
          : 0.299 * pixels[i] + 0.587 * pixels[i + 1] + 0.114 * pixels[i + 2];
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
      return out;
    }

    function computeOtsuThreshold(imageData) {
      const pixels = imageData.data;
      const hist = new Array(256).fill(0);
      const total = imageData.width * imageData.height;
      for (let i = 0; i < pixels.length; i += 4) {
        const gray = Math.round(0.299 * pixels[i] + 0.587 * pixels[i + 1] + 0.114 * pixels[i + 2]);
        hist[gray] += 1;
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

    function binarizeImageData(imageData, threshold) {
      const out = cloneImageData(imageData);
      const pixels = out.data;
      for (let i = 0; i < pixels.length; i += 4) {
        const gray = 0.299 * pixels[i] + 0.587 * pixels[i + 1] + 0.114 * pixels[i + 2];
        const value = gray < threshold ? 0 : 255;
        pixels[i] = value;
        pixels[i + 1] = value;
        pixels[i + 2] = value;
        pixels[i + 3] = 255;
      }
      return out;
    }

    function cropImageData(imageData, crop) {
      const x = Math.max(0, Math.round(crop.x));
      const y = Math.max(0, Math.round(crop.y));
      const width = Math.min(imageData.width - x, Math.max(1, Math.round(crop.width)));
      const height = Math.min(imageData.height - y, Math.max(1, Math.round(crop.height)));
      const out = new ImageData(width, height);
      const src = imageData.data;
      const dst = out.data;
      for (let row = 0; row < height; row++) {
        const start = ((y + row) * imageData.width + x) * 4;
        dst.set(src.subarray(start, start + width * 4), row * width * 4);
      }
      return out;
    }

    function detectBarcodeBands(imageData) {
      const stepX = Math.max(1, Math.round(imageData.width / 360));
      const rowScores = new Array(imageData.height).fill(0);
      const pixels = imageData.data;
      for (let y = 0; y < imageData.height; y++) {
        let transitions = 0;
        let rowStart = y * imageData.width * 4;
        let prev = 0.299 * pixels[rowStart] + 0.587 * pixels[rowStart + 1] + 0.114 * pixels[rowStart + 2];
        for (let x = stepX; x < imageData.width; x += stepX) {
          const i = rowStart + x * 4;
          const lum = 0.299 * pixels[i] + 0.587 * pixels[i + 1] + 0.114 * pixels[i + 2];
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
          if (yy >= 0 && yy < imageData.height) {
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
      for (let y = 0; y < imageData.height; y++) {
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
      return runs
        .filter((run) => run.y1 - run.y0 + 1 >= 3)
        .map((run) => {
          const length = run.y1 - run.y0 + 1;
          let sum = 0;
          for (let y = run.y0; y <= run.y1; y++) sum += smooth[y];
          const avg = sum / length;
          return { ...run, length, score: avg * Math.sqrt(length) };
        })
        .sort((a, b) => b.score - a.score)
        .slice(0, 2)
        .map((run) => {
          const pad = Math.max(Math.round(run.length * 0.45), 20);
          const y0 = Math.max(0, run.y0 - pad);
          const y1 = Math.min(imageData.height, run.y1 + pad);
          return { x: 0, y: y0, width: imageData.width, height: y1 - y0 };
        });
    }

    async function decodePhotoFile(file) {
      const PHOTO_BUDGET_MS = 5000;
      photoDeadline = performance.now() + PHOTO_BUDGET_MS;
      lastPhotoRejected = null;
      const img = await loadImage(file);

      // Decode a single downscaled canvas; barcodes don't need megapixel resolution.
      const baseCanvas = makeScaledCanvas(img, 1400);
      if (!baseCanvas) throw new Error("Could not prepare image.");
      let text = await decodeWithNativeDetector(baseCanvas, "native detector 1400px");
      if (text) return { text, variant: "native detector" };

      const baseImageData = canvasImageData(baseCanvas);
      if (!baseImageData) throw new Error("Could not read image pixels.");
      text = await decodeWithZXingWasm(baseImageData, "zxing-wasm direct 1400px");
      if (text) return { text, variant: "zxing-wasm direct" };

      if (!outOfTime()) {
        const largeCanvas = makeScaledCanvas(img, 2000);
        if (largeCanvas && (largeCanvas.width !== baseCanvas.width || largeCanvas.height !== baseCanvas.height)) {
          const largeData = canvasImageData(largeCanvas);
          if (largeData) {
            text = await decodeWithZXingWasm(largeData, "zxing-wasm direct 2000px");
            if (text) return { text, variant: "zxing-wasm direct high-res" };
          }
        }
      }

      if (!outOfTime()) {
        text = await decodeWithZXingWasm(baseImageData, "zxing-wasm tryHarder 1400px", { tryHarder: true });
        if (text) return { text, variant: "zxing-wasm tryHarder" };
      }

      // Color-normalized/stretched grayscale variants (color casts, flat contrast).
      for (const [mode, label] of [
        ["max", "max-channel stretch"],
        ["luma", "luminance stretch"],
      ]) {
        if (outOfTime()) break;
        const variantData = stretchImageData(baseImageData, mode);
        text = await decodeWithZXingWasm(variantData, "zxing-wasm " + label + " 1400px");
        if (text) return { text, variant: label };
      }

      // Otsu binarized variants on the base image.
      if (!outOfTime()) {
        const otsu = computeOtsuThreshold(baseImageData);
        const thresholds = Array.from(new Set([
          Math.max(20, Math.round(otsu * 0.8)),
          Math.max(20, Math.round(otsu)),
          Math.min(245, Math.round(otsu * 1.25)),
        ]));
        for (const threshold of thresholds) {
          if (outOfTime()) break;
          const binaryData = binarizeImageData(baseImageData, threshold);
          text = await decodeWithZXingWasm(binaryData, "zxing-wasm binary t" + threshold + " 1400px");
          if (text) return { text, variant: "binarized threshold " + threshold };
        }
      }

      // ROI-first: detect dense horizontal barcode bands and try cropped variants.
      if (!outOfTime()) {
        const bands = detectBarcodeBands(baseImageData);
        for (let index = 0; index < bands.length; index++) {
          if (outOfTime()) break;
          const band = bands[index];
          const cropped = cropImageData(baseImageData, band);
          const label = "band " + (index + 1);
          text = await decodeWithZXingWasm(cropped, "zxing-wasm " + label + " direct");
          if (text) return { text, variant: label + " direct" };
          if (outOfTime()) break;
          const stretched = stretchImageData(cropped, "max");
          text = await decodeWithZXingWasm(stretched, "zxing-wasm " + label + " max stretch");
          if (text) return { text, variant: label + " max stretch" };
          if (outOfTime()) break;
          const threshold = computeOtsuThreshold(cropped);
          const binary = binarizeImageData(cropped, threshold);
          text = await decodeWithZXingWasm(binary, "zxing-wasm " + label + " binary");
          if (text) return { text, variant: label + " binary" };
        }
      }

      // Last resort: let the decoder look for non-ISBN retail/industrial formats so we can
      // explain that a shorter add-on barcode was found.
      if (!outOfTime() && !lastPhotoRejected) {
        text = await decodeWithZXingWasm(baseImageData, "zxing-wasm fallback formats", {
          formats: ["EAN13", "EAN8", "UPCA", "Code128"],
          tryHarder: true,
        });
        if (text) return { text, variant: "zxing-wasm fallback formats" };
      }

      if (lastPhotoRejected) {
        diagnostics.lastError = "Only non-ISBN barcode detected: " + lastPhotoRejected;
        updateDiagnostics();
        const error = new Error("Only a non-ISBN barcode was detected.");
        error.code = "NON_ISBN";
        error.value = lastPhotoRejected;
        throw error;
      }
      if (outOfTime()) {
        diagnostics.lastError = "Photo scan exceeded " + Math.round(PHOTO_BUDGET_MS / 1000) + "s.";
        updateDiagnostics();
        const error = new Error("Photo scan timed out.");
        error.code = "TIMEOUT";
        throw error;
      }
      diagnostics.lastError = "No barcode found.";
      updateDiagnostics();
      const error = new Error("No barcode found.");
      error.code = "NOT_FOUND";
      throw error;
    }

    async function scanPhotoFile(file) {
      if (!file) return;
      clearScanStatus();
      setScanStatus("Scanning photo...");
      scanButton.disabled = true;
      diagnostics.attempts = 0;
      diagnostics.attemptLog = [];
      diagnostics.lastError = null;
      diagnostics.lastAttempt = null;
      diagnostics.lastRejected = null;
      diagnostics.nativeDetector = typeof global.BarcodeDetector !== "undefined";
      diagnostics.zxingWasm = !!(global.ZXingWASM && typeof global.ZXingWASM.readBarcodes === "function");
      updateDiagnostics();
      // Let the status paint before doing canvas work.
      await new Promise((resolve) => {
        if (typeof requestAnimationFrame === "function") requestAnimationFrame(() => resolve());
        else setTimeout(resolve, 0);
      });
      try {
        const decoded = await decodePhotoFile(file);
        const decodedText = decoded.text;
        diagnostics.lastAttempt = decoded.variant;
        diagnostics.lastDecoded = decodedText;
        diagnostics.lastDecodedAt = new Date().toISOString();
        diagnostics.lastError = null;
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
        } else if (err && err.code === "TIMEOUT") {
          setScanError("Could not read a barcode within 5 seconds. Try again with the barcode clearly in frame, or enter the ISBN manually.");
        } else {
          setScanError("Could not read a barcode from that photo. Try again with the barcode clearly in frame, or enter the ISBN manually.");
        }
      } finally {
        photoDeadline = 0;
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

  function renderCoverChoices(container, candidates, selectedUrl, onChange) {
    if (!container) return;
    const unique = [];
    const seen = new Set();
    for (const candidate of candidates || []) {
      const url = candidate && candidate.url ? String(candidate.url) : "";
      if (!url || seen.has(url)) continue;
      seen.add(url);
      unique.push({
        url,
        label: candidate.label || candidate.source || "Provider",
      });
    }
    container.replaceChildren();
    if (unique.length < 2) {
      container.classList.add("hidden");
      if (unique.length === 1 && typeof onChange === "function") onChange(unique[0].url);
      return;
    }
    container.classList.remove("hidden");

    const heading = document.createElement("p");
    heading.className = "form-label";
    heading.textContent = "Choose cover (" + unique.length + " available)";
    container.appendChild(heading);

    const grid = document.createElement("div");
    grid.className = "cover-choices-grid";
    const groupName = "cover-choice-" + (++coverChoiceGroup);
    const currentUrl = selectedUrl && unique.some((item) => item.url === selectedUrl)
      ? selectedUrl
      : unique[0].url;

    for (const candidate of unique) {
      const option = document.createElement("label");
      option.className = "cover-option" + (candidate.url === currentUrl ? " selected" : "");
      const radio = document.createElement("input");
      radio.type = "radio";
      radio.name = groupName;
      radio.value = candidate.url;
      radio.checked = candidate.url === currentUrl;
      option.appendChild(radio);
      const img = document.createElement("img");
      img.src = candidate.url;
      img.alt = "Cover from " + candidate.label;
      img.loading = "lazy";
      img.addEventListener("error", () => img.classList.add("cover-missing"));
      option.appendChild(img);
      const label = document.createElement("span");
      label.textContent = candidate.label;
      option.appendChild(label);
      radio.addEventListener("change", () => {
        grid.querySelectorAll(".cover-option").forEach((el) => el.classList.remove("selected"));
        option.classList.add("selected");
        if (typeof onChange === "function") onChange(candidate.url);
      });
      grid.appendChild(option);
    }
    container.appendChild(grid);
    if (typeof onChange === "function") onChange(currentUrl);
  }

  const METADATA_FIELD_LABELS = {
    title: "Title",
    subtitle: "Subtitle",
    series: "Series",
    authors: "Authors",
    publisher: "Publisher",
    published_date: "Published year",
    description: "Description",
    genres: "Genres",
  };

  function metadataOptionText(field, value) {
    if (field === "series" && value && typeof value === "object") {
      return [value.name, value.position ? "#" + value.position : ""].filter(Boolean).join(" ");
    }
    if (Array.isArray(value)) return value.join(", ");
    if (value == null || value === "") return "(none)";
    const text = String(value);
    if (field === "description" && text.length > 240) return text.slice(0, 240) + "…";
    return text;
  }

  function applyFieldToBook(book, field, value) {
    if (field === "series") {
      book.series_name = value && value.name ? value.name : null;
      book.series_position = value && value.position ? value.position : null;
    } else if (field === "authors" || field === "genres") {
      book[field] = Array.isArray(value) ? value : [];
    } else {
      book[field] = value;
    }
    return book;
  }

  function renderFieldOptions(container, options, onSelect, config) {
    if (!container) return;
    config = config || {};
    const noneLabel = config.noneLabel || "None";
    const groups = new Map();
    for (const option of options || []) {
      if (!option || !option.field) continue;
      if (!groups.has(option.field)) groups.set(option.field, []);
      groups.get(option.field).push(option);
    }
    container.replaceChildren();
    if (!groups.size) {
      container.classList.add("hidden");
      return;
    }
    container.classList.remove("hidden");
    let groupIndex = 0;
    for (const [field, fieldOptions] of groups) {
      groupIndex += 1;
      const group = document.createElement("div");
      group.className = "metadata-field-group";
      const heading = document.createElement("p");
      heading.className = "form-label";
      heading.textContent = METADATA_FIELD_LABELS[field] || field;
      group.appendChild(heading);

      const name = "metadata-field-" + groupIndex + "-" + Math.random().toString(36).slice(2, 8);
      let defaultOption = fieldOptions.find((option) => option.is_default) || fieldOptions[0];
      for (const option of fieldOptions) {
        const label = document.createElement("label");
        label.className = "metadata-option" + (option === defaultOption ? " selected" : "");
        const radio = document.createElement("input");
        radio.type = "radio";
        radio.name = name;
        radio.checked = option === defaultOption;
        label.appendChild(radio);
        const value = document.createElement("span");
        value.className = "metadata-option-value";
        value.textContent = metadataOptionText(field, option.value);
        label.appendChild(value);
        if (option.label) {
          const badge = document.createElement("span");
          badge.className = "metadata-option-source";
          badge.textContent = option.label;
          label.appendChild(badge);
        }
        radio.addEventListener("change", () => {
          group.querySelectorAll(".metadata-option").forEach((el) => el.classList.remove("selected"));
          label.classList.add("selected");
          if (typeof onSelect === "function") onSelect(field, option.value, option);
        });
        group.appendChild(label);
      }

      const noneLabelEl = document.createElement("label");
      noneLabelEl.className = "metadata-option metadata-option-none";
      const noneRadio = document.createElement("input");
      noneRadio.type = "radio";
      noneRadio.name = name;
      noneRadio.value = "__none__";
      noneLabelEl.appendChild(noneRadio);
      const noneValue = document.createElement("span");
      noneValue.className = "metadata-option-value";
      noneValue.textContent = noneLabel;
      noneLabelEl.appendChild(noneValue);
      noneRadio.addEventListener("change", () => {
        group.querySelectorAll(".metadata-option").forEach((el) => el.classList.remove("selected"));
        noneLabelEl.classList.add("selected");
        if (typeof onSelect === "function") {
          onSelect(field, null, { field: field, value: null, source: "none", label: noneLabel });
        }
      });
      group.appendChild(noneLabelEl);
      container.appendChild(group);
    }
  }

  async function loadSummary(element) {
    if (!element) return;
    const result = await api("v1/summary");
    if (!result.ok || !result.data) return;
    const summary = result.data;
    const books = summary.books || 0;
    const copies = summary.copies || 0;
    const activeLoans = summary.active_loans || 0;
    const overdueLoans = summary.overdue_loans || 0;
    const parts = [
      { text: books + " " + (books === 1 ? "book" : "books") },
      { text: copies + " " + (copies === 1 ? "copy" : "copies") },
    ];
    if (activeLoans > 0) {
      parts.push({
        text: activeLoans + " " + (activeLoans === 1 ? "active loan" : "active loans"),
        className: "summary-active",
      });
    }
    if (overdueLoans > 0) {
      parts.push({ text: overdueLoans + " overdue", className: "summary-overdue" });
    }
    element.replaceChildren();
    parts.forEach((part, index) => {
      if (index) element.appendChild(document.createTextNode(" · "));
      const span = document.createElement("span");
      span.textContent = part.text;
      if (part.className) span.className = part.className;
      element.appendChild(span);
    });
  }

  function ownerOptions(access) {
    const members = access && Array.isArray(access.household_members)
      ? access.household_members
      : [];
    return members.map((name) => String(name || "").trim()).filter(Boolean);
  }

  async function loadAccess() {
    const result = await api("v1/access");
    if (!result.ok || !result.data) {
      // Safe default: assume guest/limited.
      return { role: "guest", can_browse: true, can_checkout: true, can_return: true, can_add_copy: false, can_manage_locations: false, can_manage_copies: false, can_manage_owners: false, can_view_active_loans: false };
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
    document.querySelectorAll(".menu-section").forEach((section) => {
      const hasVisible = Array.from(section.children).some((el) => !el.classList.contains("hidden"));
      section.classList.toggle("hidden", !hasVisible);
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

  function isFocusableElement(element) {
    if (!element || !element.isConnected) return false;
    if (element.classList.contains("hidden")) return false;
    return Boolean(element.offsetWidth || element.offsetHeight || element.getClientRects().length);
  }

  function focusableElements(root) {
    const selector = [
      "a[href]",
      "button:not([disabled])",
      "input:not([disabled]):not([type='hidden'])",
      "select:not([disabled])",
      "textarea:not([disabled])",
      "[tabindex]:not([tabindex='-1'])",
    ].join(",");
    return Array.from(root.querySelectorAll(selector)).filter(isFocusableElement);
  }

  function focusFirstInSheet(sheet) {
    const preferred = sheet.querySelector("[data-close-sheet]");
    const target = isFocusableElement(preferred) ? preferred : focusableElements(sheet)[0];
    if (target) {
      target.focus({ preventScroll: true });
      return;
    }
    const panel = sheet.querySelector(".sheet-panel");
    if (panel) {
      panel.setAttribute("tabindex", "-1");
      panel.focus({ preventScroll: true });
    }
  }

  function openSheet(id, trigger) {
    const sheet = document.getElementById(id);
    if (!sheet || !sheet.classList.contains("hidden")) return;
    const candidate = trigger || document.activeElement;
    if (candidate && candidate instanceof HTMLElement && !sheet.contains(candidate) && isFocusableElement(candidate)) {
      sheetReturnFocus.set(id, candidate);
    } else {
      sheetReturnFocus.delete(id);
    }
    sheet.classList.remove("hidden");
    sheet.setAttribute("aria-hidden", "false");
    document.body.classList.add("sheet-open");
    focusFirstInSheet(sheet);
  }

  function closeSheet(id) {
    const sheet = document.getElementById(id);
    if (!sheet || sheet.classList.contains("hidden")) return;
    sheet.classList.add("hidden");
    sheet.setAttribute("aria-hidden", "true");
    const otherSheetOpen = Boolean(document.querySelector(".sheet:not(.hidden)"));
    if (!otherSheetOpen) {
      document.body.classList.remove("sheet-open");
    }
    const trigger = sheetReturnFocus.get(id);
    sheetReturnFocus.delete(id);
    if (otherSheetOpen) return;
    if (trigger && isFocusableElement(trigger)) {
      trigger.focus({ preventScroll: true });
      return;
    }
    const fallback = document.getElementById("menu-button")
      || document.querySelector("header button, main button, main a[href], button, a[href]");
    if (fallback && isFocusableElement(fallback)) {
      fallback.focus({ preventScroll: true });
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
      if (sheet.classList.contains("hidden")) return;
      if (e.key === "Escape") {
        e.preventDefault();
        closeSheet(id);
        return;
      }
      if (e.key !== "Tab") return;
      const focusables = focusableElements(sheet);
      if (!focusables.length) {
        e.preventDefault();
        return;
      }
      const first = focusables[0];
      const last = focusables[focusables.length - 1];
      const active = document.activeElement;
      if (e.shiftKey) {
        if (active === first || !sheet.contains(active)) {
          e.preventDefault();
          last.focus();
        }
      } else if (active === last || !sheet.contains(active)) {
        e.preventDefault();
        first.focus();
      }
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
    renderCoverChoices: renderCoverChoices,
    renderFieldOptions: renderFieldOptions,
    applyFieldToBook: applyFieldToBook,
    loadSummary: loadSummary,
    loadAccess: loadAccess,
    ownerOptions: ownerOptions,
    applyAccess: applyAccess,
    initAccess: initAccess,
    openSheet: openSheet,
    closeSheet: closeSheet,
    wireSheet: wireSheet,
  };
})(window);
