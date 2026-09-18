const scannerDiv = document.getElementById("scanner");
const scanButton = document.getElementById("scan-button");
const scanHint = document.getElementById("scan-hint");
const manualForm = document.getElementById("manual-form");
const manualInput = document.getElementById("manual-input");
const statusEl = document.getElementById("status");
const resultEl = document.getElementById("result");
const saveSection = document.getElementById("save-section");
const saveForm = document.getElementById("save-form");
const saveIsbn = document.getElementById("save-isbn");
const saveLocation = document.getElementById("save-location");
const locationNote = document.getElementById("location-note");
const saveOwner = document.getElementById("save-owner");
const saveInventory = document.getElementById("save-inventory");
const saveNotes = document.getElementById("save-notes");
const bookTitle = document.getElementById("book-title");
const bookAuthors = document.getElementById("book-authors");
const bookSubtitle = document.getElementById("book-subtitle");
const bookPublisher = document.getElementById("book-publisher");
const bookPublished = document.getElementById("book-published");
const bookCover = document.getElementById("book-cover");
const bookDescription = document.getElementById("book-description");
const existingCopiesEl = document.getElementById("existing-copies");

const FORMATS = [
  Html5QrcodeSupportedFormats.EAN_13,
  Html5QrcodeSupportedFormats.EAN_8,
  Html5QrcodeSupportedFormats.UPC_A,
  Html5QrcodeSupportedFormats.CODE_128,
];
let metadataSource = "manual";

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
  saveSection.classList.add("hidden");

  if (data.book) {
    renderBook(data);
    showSaveSection(data);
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

    if (data.isbn_13) {
      showSaveSection(data);
    }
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

function showSaveSection(data) {
  const book = data.book || {};
  saveIsbn.value = data.isbn_13 || "";
  metadataSource = book.metadata_source || "manual";
  bookTitle.value = book.title || "";
  bookAuthors.value = (book.authors || []).join(", ");
  bookSubtitle.value = book.subtitle || "";
  bookPublisher.value = book.publisher || "";
  bookPublished.value = book.published_date || "";
  bookCover.value = book.cover_url || "";
  bookDescription.value = book.description || "";
  saveOwner.value = "";
  saveInventory.value = "";
  saveNotes.value = "";
  existingCopiesEl.replaceChildren();
  saveSection.classList.remove("hidden");
  if (data.found_existing) {
    loadExistingCopies(data.isbn_13);
  }
}

function showError(message) {
  statusEl.textContent = message;
  statusEl.className = "banner error";
  statusEl.classList.remove("hidden");
}

async function loadExistingCopies(isbn13) {
  if (!isbn13) return;
  let copies;
  try {
    const response = await fetch("/v1/copies?isbn=" + encodeURIComponent(isbn13));
    if (!response.ok) return;
    copies = await response.json();
  } catch (err) {
    return;
  }
  existingCopiesEl.replaceChildren();
  if (!copies.length) return;
  const note = document.createElement("p");
  note.className = "existing-note";
  note.textContent = "Already in your catalog — adding another copy.";
  existingCopiesEl.appendChild(note);
  const list = document.createElement("ul");
  list.className = "existing-list";
  for (const copy of copies) {
    const item = document.createElement("li");
    item.textContent = [
      copy.location ? copy.location.name : "No location",
      copy.inventory_code ? "inventory " + copy.inventory_code : "",
      copy.status,
    ]
      .filter(Boolean)
      .join(" · ");
    list.appendChild(item);
  }
  existingCopiesEl.appendChild(list);
}

function hideStatus() {
  statusEl.classList.add("hidden");
}

async function loadLocations() {
  try {
    const response = await fetch("/v1/locations");
    if (!response.ok) throw new Error("bad status");
    const locations = await response.json();
    saveLocation.replaceChildren();
    for (const location of locations) {
      const option = document.createElement("option");
      option.value = location.id;
      option.textContent = location.name;
      saveLocation.appendChild(option);
    }
    saveLocation.disabled = locations.length === 0;
    locationNote.textContent = locations.length
      ? ""
      : "No locations yet — run `uv run bibliomia seed-dev`.";
  } catch (err) {
    saveLocation.disabled = true;
    locationNote.textContent = "Could not load locations.";
  }
}

initScanner();

saveForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const isbn = saveIsbn.value.trim();
  const locationId = Number(saveLocation.value);
  if (!isbn || !locationId) {
    showError("ISBN and location are required.");
    return;
  }
  const authors = bookAuthors.value
    .split(",")
    .map((name) => name.trim())
    .filter(Boolean);
  const payload = {
    isbn,
    location_id: locationId,
    owner_name: saveOwner.value.trim() || null,
    inventory_code: saveInventory.value.trim() || null,
    notes: saveNotes.value.trim() || null,
    book: {
      title: bookTitle.value.trim(),
      subtitle: bookSubtitle.value.trim() || null,
      authors,
      publisher: bookPublisher.value.trim() || null,
      published_date: bookPublished.value.trim() || null,
      cover_url: bookCover.value.trim() || null,
      description: bookDescription.value.trim() || null,
      metadata_source: metadataSource,
    },
  };
  let data;
  try {
    const response = await fetch("/v1/copies", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    data = await response.json();
    if (!response.ok) {
      showError(data.detail || "Could not save the copy.");
      return;
    }
  } catch (err) {
    showError("Could not reach the server.");
    return;
  }
  const selected = saveLocation.selectedOptions[0];
  const locationName = selected ? selected.textContent : "";
  showStatus("Added to " + locationName + ". Scan another.");
  saveSection.classList.add("hidden");
  resultEl.classList.add("hidden");
  resultEl.replaceChildren();
});

loadLocations();