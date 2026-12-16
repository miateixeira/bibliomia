let ACCESS = { household_members: [], default_owner_name: "" };
Bibliomia.initAccess().then((a) => { ACCESS = a || ACCESS; populateOwners(); });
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

let metadataSource = "manual";

const showStatus = Bibliomia.showStatus;
const showError = Bibliomia.showError;
const hideStatus = Bibliomia.hideStatus;

const { stop: stopScan } = Bibliomia.setupScanner(resolveBarcode);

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
    const response = await fetch("v1/books/resolve", {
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
    renderPossibleDuplicates(data);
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
    ["Genres", (book.genres || []).join(", ")],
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

  const otherWarnings = (data.warnings || []).filter((w) => !String(w).startsWith("Possible duplicate"));
  if (otherWarnings.length) {
    const paragraph = document.createElement("p");
    paragraph.className = "warning-note";
    paragraph.textContent = otherWarnings.join(" ");
    card.appendChild(paragraph);
  }

  resultEl.appendChild(card);
}

function renderPossibleDuplicates(data) {
  const duplicates = data.possible_duplicates || [];
  if (!duplicates.length) return;
  const card = document.createElement("div");
  card.className = "card warning";
  const title = document.createElement("p");
  title.className = "card-title";
  title.textContent = "Possible duplicate in your catalog";
  card.appendChild(title);
  const note = document.createElement("p");
  note.textContent = "A book with the same title and author already exists under a different ISBN. Review it before saving.";
  card.appendChild(note);
  const list = document.createElement("ul");
  list.className = "existing-list";
  for (const book of duplicates) {
    const item = document.createElement("li");
    const label = [book.title, (book.authors || []).join(", ")].filter(Boolean).join(" — ");
    item.appendChild(document.createTextNode(label + " "));
    const link = document.createElement("a");
    link.href = "./?book=" + encodeURIComponent(book.id);
    link.textContent = "View in Library";
    item.appendChild(link);
    list.appendChild(item);
  }
  card.appendChild(list);
  resultEl.appendChild(card);
}

function sourceLabel(source) {
  if (source === "open_library") return "Metadata from Open Library";
  if (source === "google_books") return "Metadata from Google Books";
  if (source === "manual") return "Manual metadata";
  return "Metadata from " + source;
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
  const bookGenres = document.getElementById("book-genres");
  if (bookGenres) bookGenres.value = (book.genres || []).join(", ");
  bookCover.value = book.cover_url || "";
  bookDescription.value = book.description || "";
  setOwnerDefault();
  saveInventory.value = "";
  saveNotes.value = "";
  existingCopiesEl.replaceChildren();
  saveSection.classList.remove("hidden");
  if (data.found_existing) {
    loadExistingCopies(data);
  }
}

async function loadExistingCopies(data) {
  const isbn13 = data.isbn_13;
  let copies = data.existing_copies || [];
  if (!copies.length && isbn13) {
    try {
      const response = await fetch("v1/copies?isbn=" + encodeURIComponent(isbn13));
      if (!response.ok) return;
      copies = await response.json();
    } catch (err) {
      return;
    }
  }
  existingCopiesEl.replaceChildren();
  if (!copies.length) return;
  const note = document.createElement("p");
  note.className = "existing-note";
  note.textContent = "Already in your catalog — adding another copy.";
  if (data.book && data.book.id) {
    note.appendChild(document.createTextNode(" "));
    const link = document.createElement("a");
    link.href = "./?book=" + encodeURIComponent(data.book.id);
    link.textContent = "View in Library";
    note.appendChild(link);
  }
  existingCopiesEl.appendChild(note);
  const list = document.createElement("ul");
  list.className = "existing-list";
  for (const copy of copies) {
    const item = document.createElement("li");
    item.textContent = [
      copy.location ? copy.location.name : "No location",
      copy.owner_name ? "owner " + copy.owner_name : "",
      copy.inventory_code ? "inventory " + copy.inventory_code : "",
      copy.status,
    ]
      .filter(Boolean)
      .join(" · ");
    list.appendChild(item);
  }
  existingCopiesEl.appendChild(list);
}

function populateOwners() {
  if (!saveOwner) return;
  const members = (ACCESS.household_members && ACCESS.household_members.length)
    ? ACCESS.household_members
    : (ACCESS.default_owner_name ? [ACCESS.default_owner_name] : []);
  saveOwner.replaceChildren();
  const placeholder = document.createElement("option");
  placeholder.value = "";
  placeholder.textContent = members.length ? "Select an owner" : "No household members configured";
  placeholder.disabled = true;
  placeholder.selected = true;
  saveOwner.appendChild(placeholder);
  for (const name of members) {
    const opt = document.createElement("option");
    opt.value = name;
    opt.textContent = name;
    saveOwner.appendChild(opt);
  }
  saveOwner.disabled = members.length === 0;
  setOwnerDefault();
}

function setOwnerDefault() {
  if (!saveOwner) return;
  const def = ACCESS.default_owner_name || "";
  if (def && Array.from(saveOwner.options).some((o) => o.value === def)) {
    saveOwner.value = def;
  } else if (saveOwner.options.length > 1) {
    // keep placeholder selected
    saveOwner.selectedIndex = 0;
  }
}

async function loadLocations() {
  try {
    const response = await fetch("v1/locations");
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
    locationNote.replaceChildren();
    if (!locations.length) {
      locationNote.append(document.createTextNode("No locations yet. "));
      const link = document.createElement("a");
      link.href = "locations";
      link.textContent = "Add a location";
      locationNote.appendChild(link);
      locationNote.append(document.createTextNode(" first."));
    }
  } catch (err) {
    saveLocation.disabled = true;
    locationNote.textContent = "Could not load locations.";
  }
}

saveForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const isbn = saveIsbn.value.trim();
  const locationId = Number(saveLocation.value);
  const ownerName = saveOwner.value.trim();
  if (!isbn || !locationId) {
    showError("ISBN and location are required.");
    return;
  }
  if (!ownerName) {
    showError("Owner is required.");
    return;
  }
  const authors = bookAuthors.value
    .split(",")
    .map((name) => name.trim())
    .filter(Boolean);
  const genres = (document.getElementById("book-genres")?.value || "")
    .split(",")
    .map((name) => name.trim())
    .filter(Boolean);
  const payload = {
    isbn,
    location_id: locationId,
    owner_name: ownerName,
    inventory_code: saveInventory.value.trim() || null,
    notes: saveNotes.value.trim() || null,
    book: {
      title: bookTitle.value.trim(),
      subtitle: bookSubtitle.value.trim() || null,
      authors,
      genres,
      publisher: bookPublisher.value.trim() || null,
      published_date: bookPublished.value.trim() || null,
      cover_url: bookCover.value.trim() || null,
      description: bookDescription.value.trim() || null,
      metadata_source: metadataSource,
    },
  };
  let data;
  try {
    const response = await fetch("v1/copies", {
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
loadGenreSuggestions();

async function loadGenreSuggestions() {
  const list = document.getElementById("genre-suggestions");
  if (!list) return;
  const result = await Bibliomia.api("v1/genres?include_canonical=true");
  if (!result.ok) return;
  list.replaceChildren();
  for (const genre of (result.data || [])) {
    const opt = document.createElement("option");
    opt.value = genre;
    list.appendChild(opt);
  }
}

const params = new URLSearchParams(window.location.search);
const prefillIsbn = params.get('isbn');
if (prefillIsbn) {
  manualInput.value = prefillIsbn;
  resolveBarcode(prefillIsbn);
}