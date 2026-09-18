const scannerDiv = document.getElementById("scanner");
const scanButton = document.getElementById("scan-button");
const scanHint = document.getElementById("scan-hint");
const manualForm = document.getElementById("manual-form");
const manualInput = document.getElementById("manual-input");
const statusEl = document.getElementById("status");
const resultEl = document.getElementById("result");

const FORMATS = [
  Html5QrcodeSupportedFormats.EAN_13,
  Html5QrcodeSupportedFormats.EAN_8,
  Html5QrcodeSupportedFormats.UPC_A,
  Html5QrcodeSupportedFormats.CODE_128,
];

let scanner = null;
let scanning = false;

function initScanner() {
  if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
    scanButton.disabled = true;
    scanButton.textContent = "Camera unavailable — needs HTTPS or localhost";
    return;
  }
  scanner = new Html5Qrcode("scanner");
}

async function startScan() {
  if (!scanner || scanning) return;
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
        stopScan();
        showStatus("Looking up " + decodedText);
        resolveBarcode(decodedText);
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

async function stopScan() {
  if (!scanner || !scanning) return;
  try {
    await scanner.stop();
  } catch (err) {
    // ignore stop errors; best effort
  }
  scannerDiv.classList.add("hidden");
  scanHint.classList.add("hidden");
  scanButton.textContent = "Start camera scan";
  scanning = false;
}

scanButton.addEventListener("click", () => {
  if (scanning) {
    stopScan();
  } else {
    startScan();
  }
});

manualForm.addEventListener("submit", (event) => {
  event.preventDefault();
  const value = manualInput.value.trim();
  if (!value) return;
  stopScan();
  showStatus("Looking up " + value);
  resolveBarcode(value);
});

async function resolveBarcode(text) {
  let data;
  try {
    const response = await fetch("/v1/books/resolve", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ isbn: text }),
    });
    data = await response.json();
    if (!response.ok) {
      showError(data.detail || "Lookup failed.");
      return;
    }
  } catch (err) {
    showError("Could not reach the server.");
    return;
  }
  hideStatus();
  renderResult(data);
}

function renderResult(data) {
  resultEl.replaceChildren();
  resultEl.classList.remove("hidden");
  manualInput.value = "";

  if (data.book) {
    renderBook(data);
    return;
  }
  if (data.warnings && data.warnings.length) {
    const card = document.createElement("div");
    card.className = "card warning";

    const title = document.createElement("p");
    title.className = "card-title";
    title.textContent = "Couldn't identify that barcode";
    card.appendChild(title);

    for (const message of data.warnings) {
      const paragraph = document.createElement("p");
      paragraph.textContent = message;
      card.appendChild(paragraph);
    }

    if (data.isbn_13) {
      const paragraph = document.createElement("p");
      paragraph.textContent = "Normalized ISBN-13: " + data.isbn_13;
      card.appendChild(paragraph);
    }

    resultEl.appendChild(card);
  }
}

function renderBook(data) {
  const book = data.book;
  const card = document.createElement("div");
  card.className = "card";

  const heading = document.createElement("div");
  heading.className = "heading";
  card.appendChild(heading);

  const title = document.createElement("h2");
  title.textContent = book.title || "(untitled)";
  heading.appendChild(title);

  const meta = document.createElement("p");
  meta.className = "meta";
  meta.textContent =
    [
      data.found_existing ? "Already in your catalog" : sourceLabel(data.source),
      data.isbn_13 ? "ISBN-13 " + data.isbn_13 : null,
    ]
      .filter(Boolean)
      .join(" · ");
  heading.appendChild(meta);

  if (book.cover_url) {
    const img = document.createElement("img");
    img.className = "cover";
    img.alt = "Book cover";
    img.loading = "lazy";
    img.src = book.cover_url;
    img.addEventListener("error", () => img.remove());
    card.appendChild(img);
  }

  if (book.authors && book.authors.length) {
    const paragraph = document.createElement("p");
    paragraph.className = "authors";
    paragraph.textContent = book.authors.join(", ");
    card.appendChild(paragraph);
  }

  const fields = [
    ["Publisher", book.publisher],
    ["Published", book.published_date],
  ];
  for (const [label, value] of fields) {
    if (!value) continue;
    const paragraph = document.createElement("p");
    paragraph.className = "field";
    paragraph.appendChild(document.createTextNode(label + ": "));
    const strong = document.createElement("strong");
    strong.textContent = value;
    paragraph.appendChild(strong);
    card.appendChild(paragraph);
  }

  if (book.description) {
    const paragraph = document.createElement("p");
    paragraph.className = "description";
    paragraph.textContent = book.description;
    card.appendChild(paragraph);
  }

  if (data.warnings && data.warnings.length) {
    const paragraph = document.createElement("p");
    paragraph.className = "warning-note";
    paragraph.textContent = data.warnings.join(" ");
    card.appendChild(paragraph);
  }

  resultEl.appendChild(card);
}

function sourceLabel(source) {
  if (source === "open_library") return "Metadata from Open Library";
  if (source === "google_books") return "Metadata from Google Books";
  if (source === "manual") return "Manual metadata";
  return "Metadata from " + source;
}

function showStatus(message) {
  statusEl.textContent = message;
  statusEl.className = "banner";
  statusEl.classList.remove("hidden");
}

function showError(message) {
  statusEl.textContent = message;
  statusEl.className = "banner error";
  statusEl.classList.remove("hidden");
}

function hideStatus() {
  statusEl.classList.add("hidden");
}

initScanner();