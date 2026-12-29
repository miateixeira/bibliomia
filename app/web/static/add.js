let ACCESS = { household_members: [], default_owner_name: "", can_manage_locations: false };
const accessReady = Bibliomia.initAccess().then((a) => { ACCESS = a || ACCESS; populateOwners(); });
const menuButton = document.getElementById("menu-button");
const headerMenu = document.getElementById("header-menu");
if (menuButton && headerMenu) {
  menuButton.addEventListener("click", () => {
    const open = headerMenu.classList.toggle("hidden");
    menuButton.setAttribute("aria-expanded", open ? "false" : "true");
  });
  document.addEventListener("click", (e) => {
    if (!headerMenu.contains(e.target) && !menuButton.contains(e.target)) {
      headerMenu.classList.add("hidden");
      menuButton.setAttribute("aria-expanded", "false");
    }
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && !headerMenu.classList.contains("hidden")) {
      headerMenu.classList.add("hidden");
      menuButton.setAttribute("aria-expanded", "false");
      menuButton.focus({ preventScroll: true });
    }
  });
}
const manualForm = document.getElementById("manual-form");
const manualInput = document.getElementById("manual-input");
const statusEl = document.getElementById("status");
const resultEl = document.getElementById("result");
const addLayout = document.getElementById("add-layout");
const saveSection = document.getElementById("save-section");
const saveForm = document.getElementById("save-form");
const saveBarStatus = document.getElementById("save-bar-status");
const saveIsbn = document.getElementById("save-isbn");
const saveLocation = document.getElementById("save-location");
const locationNote = document.getElementById("location-note");
const newLocationPanel = document.getElementById("new-location-panel");
const newLocationName = document.getElementById("new-location-name");
const newLocationCode = document.getElementById("new-location-code");
const createLocationButton = document.getElementById("create-location-button");
const cancelLocationButton = document.getElementById("cancel-location-button");
const newLocationStatus = document.getElementById("new-location-status");
const saveOwner = document.getElementById("save-owner");
const saveInventory = document.getElementById("save-inventory");
const saveNotes = document.getElementById("save-notes");
const bookTitle = document.getElementById("book-title");
const bookAuthors = document.getElementById("book-authors");
const bookSubtitle = document.getElementById("book-subtitle");
const bookPublisher = document.getElementById("book-publisher");
const bookPublished = document.getElementById("book-published");
const bookSeries = document.getElementById("book-series");
const bookSeriesPosition = document.getElementById("book-series-position");
const bookCover = document.getElementById("book-cover");
const bookDescription = document.getElementById("book-description");
const coverChoicesEl = document.getElementById("cover-choices");
const bookReferenceOnly = document.getElementById("book-reference-only");
const existingCopiesEl = document.getElementById("existing-copies");
const metadataReviewEl = document.getElementById("metadata-review");
const metadataReviewOptions = document.getElementById("metadata-review-options");
const manualAddButton = document.getElementById("manual-add-button");
const manualMetadataLookup = document.getElementById("manual-metadata-lookup");
const manualMetadataStatus = document.getElementById("manual-metadata-status");
const manualMetadataProposal = document.getElementById("manual-metadata-proposal");
const titleSearchPanel = document.getElementById("title-search-panel");
const titleSearchForm = document.getElementById("title-search-form");
const titleSearchTitle = document.getElementById("title-search-title");
const titleSearchAuthor = document.getElementById("title-search-author");
const titleSearchStatus = document.getElementById("title-search-status");
const titleSearchResults = document.getElementById("title-search-results");

let metadataSource = "manual";
const NEW_LOCATION_VALUE = "__new_location__";
let locationCodes = new Set();
let lastSelectedLocation = "";

const showStatus = Bibliomia.showStatus;
const showError = Bibliomia.showError;
const hideStatus = Bibliomia.hideStatus;

function setSaveVisible(visible) {
  if (saveSection) saveSection.classList.toggle("hidden", !visible);
  if (addLayout) addLayout.classList.toggle("split", !!visible);
  document.body.classList.toggle("add-save-open", !!visible);
}

function updateSaveBarStatus() {
  if (!saveBarStatus) return;
  const locationName = saveLocation && saveLocation.selectedOptions && saveLocation.selectedOptions[0]
    ? saveLocation.selectedOptions[0].textContent
    : "";
  const ownerName = saveOwner ? saveOwner.value : "";
  const parts = [];
  if (locationName && saveLocation.value !== NEW_LOCATION_VALUE) parts.push(locationName);
  if (ownerName) parts.push(ownerName);
  saveBarStatus.textContent = parts.length ? parts.join(" · ") : "New copy";
}

const { stop: stopScan, reset: resetScan } = Bibliomia.setupScanner(resolveBarcode);

manualForm.addEventListener("submit", (event) => {
  event.preventDefault();
  const value = manualInput.value.trim();
  if (!value) return;
  stopScan();
  resetScan?.();
  showStatus("Looking up " + value);
  resolveBarcode(value);
});

async function resolveBarcode(text, meta) {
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
  if (meta && meta.source === "ocr") {
    showStatus("Read printed ISBN " + text + " from the image.");
  }
}

function prependResultHeading() {
  const heading = document.createElement("div");
  heading.className = "section-head";
  const title = document.createElement("h2");
  title.textContent = "Review metadata";
  const sub = document.createElement("p");
  sub.className = "section-sub";
  sub.textContent = "Check the details before adding a copy.";
  heading.appendChild(title);
  heading.appendChild(sub);
  resultEl.appendChild(heading);
}

function renderResult(data) {
  resultEl.replaceChildren();
  resultEl.classList.remove("hidden");
  manualInput.value = "";
  setSaveVisible(false);
  prependResultHeading();

  if (data.book) {
    renderBook(data);
    showSaveSection(data);
    renderPossibleDuplicates(data);
    return;
  }
  if (data.warnings && data.warnings.length) {
    if (titleSearchPanel) titleSearchPanel.open = true;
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

function addPreviewPlaceholder(book) {
  const placeholder = document.createElement("div");
  placeholder.className = "book-cover book-cover-placeholder add-preview-cover";
  placeholder.setAttribute("aria-hidden", "true");
  const inner = document.createElement("div");
  inner.className = "cover-placeholder-inner";
  const versionMeta = document.querySelector('meta[name="bibliomia-version"]');
  const mark = document.createElement("img");
  mark.className = "cover-placeholder-mark";
  mark.alt = "";
  mark.src = "static/favicon.png" + (versionMeta ? "?v=" + versionMeta.content : "");
  inner.appendChild(mark);
  const title = document.createElement("span");
  title.className = "cover-placeholder-title";
  title.textContent = book.title || "Untitled";
  inner.appendChild(title);
  const authorsText = (book.authors || []).join(", ");
  if (authorsText) {
    const author = document.createElement("span");
    author.className = "cover-placeholder-author";
    author.textContent = authorsText;
    inner.appendChild(author);
  }
  placeholder.appendChild(inner);
  return placeholder;
}

function addPreviewCover(book) {
  if (!book.cover_url) return addPreviewPlaceholder(book);
  const img = document.createElement("img");
  img.className = "book-cover add-preview-cover";
  img.alt = "Book cover";
  img.loading = "lazy";
  img.src = book.cover_url;
  img.addEventListener("error", () => img.replaceWith(addPreviewPlaceholder(book)));
  return img;
}

function addPreviewMeta(container, label, value) {
  if (!value) return;
  const item = document.createElement("div");
  item.className = "meta-item";
  const labelEl = document.createElement("div");
  labelEl.className = "meta-label";
  labelEl.textContent = label;
  const valueEl = document.createElement("div");
  valueEl.className = "meta-value";
  valueEl.textContent = value;
  item.appendChild(labelEl);
  item.appendChild(valueEl);
  container.appendChild(item);
}

function renderBook(data) {
  const book = data.book;
  const card = document.createElement("div");
  card.className = "add-preview-card";
  card.appendChild(addPreviewCover(book));

  const details = document.createElement("div");
  details.className = "add-preview-details";
  const title = document.createElement("h3");
  title.className = "add-preview-title";
  title.textContent = book.title || "(untitled)";
  details.appendChild(title);

  const meta = document.createElement("p");
  meta.className = "meta";
  meta.textContent =
    [
      data.found_existing ? "Already in your catalog" : sourceLabel(data.source),
      data.isbn_13 ? "ISBN-13 " + data.isbn_13 : null,
    ]
      .filter(Boolean)
      .join(" · ");
  details.appendChild(meta);

  if (book.authors && book.authors.length) {
    const paragraph = document.createElement("p");
    paragraph.className = "add-preview-authors";
    paragraph.textContent = book.authors.join(", ");
    details.appendChild(paragraph);
  }

  const metaGrid = document.createElement("div");
  metaGrid.className = "meta-grid preview-meta-grid";
  addPreviewMeta(metaGrid, "Publisher", book.publisher);
  addPreviewMeta(metaGrid, "Published", book.published_date);
  addPreviewMeta(metaGrid, "Genres", (book.genres || []).join(", "));
  if (metaGrid.children.length) details.appendChild(metaGrid);

  if (book.description) {
    const paragraph = document.createElement("p");
    paragraph.className = "description";
    paragraph.textContent = book.description;
    details.appendChild(paragraph);
  }

  const otherWarnings = (data.warnings || []).filter((w) => !String(w).startsWith("Possible duplicate"));
  if (otherWarnings.length) {
    const paragraph = document.createElement("p");
    paragraph.className = "warning-note";
    paragraph.textContent = otherWarnings.join(" ");
    details.appendChild(paragraph);
  }

  card.appendChild(details);
  resultEl.appendChild(card);
}

function setManualMetadataStatus(message, isError) {
  if (!manualMetadataStatus) return;
  manualMetadataStatus.textContent = message || "";
  manualMetadataStatus.classList.toggle("is-error", !!isError);
}

function clearManualMetadataProposal() {
  if (manualMetadataProposal) {
    manualMetadataProposal.replaceChildren();
    manualMetadataProposal.classList.add("hidden");
  }
  setManualMetadataStatus("");
}

function applyManualMetadataToForm(data, selectedCover, fieldOverrides) {
  const proposed = data.proposed_book || {};
  const overrides = fieldOverrides || {};
  const hasOverride = (field) => Object.prototype.hasOwnProperty.call(overrides, field);
  const setTextField = (input, field, value) => {
    if (!input) return;
    if (hasOverride(field)) {
      const override = overrides[field];
      input.value = override == null ? "" : String(override);
    } else if (value != null && String(value).trim() !== "") {
      input.value = String(value);
    }
  };

  setTextField(bookTitle, "title", proposed.title);
  setTextField(bookSubtitle, "subtitle", proposed.subtitle);
  setTextField(bookPublisher, "publisher", proposed.publisher);
  setTextField(bookPublished, "published_date", proposed.published_date);
  setTextField(bookDescription, "description", proposed.description);

  if (hasOverride("series")) {
    const override = overrides.series;
    if (override && typeof override === "object") {
      if (bookSeries) bookSeries.value = override.name || "";
      if (bookSeriesPosition) bookSeriesPosition.value = override.position || "";
    } else {
      if (bookSeries) bookSeries.value = "";
      if (bookSeriesPosition) bookSeriesPosition.value = "";
    }
  } else if (proposed.series_name) {
    if (bookSeries) bookSeries.value = proposed.series_name;
    if (bookSeriesPosition) bookSeriesPosition.value = proposed.series_position || "";
  }

  if (hasOverride("authors")) {
    const override = overrides.authors;
    bookAuthors.value = Array.isArray(override) ? override.join(", ") : (override || "");
  } else if (Array.isArray(proposed.authors) && proposed.authors.length) {
    bookAuthors.value = proposed.authors.join(", ");
  }

  const genresInput = document.getElementById("book-genres");
  if (genresInput) {
    if (hasOverride("genres")) {
      const override = overrides.genres;
      genresInput.value = Array.isArray(override) ? override.join(", ") : (override || "");
    } else if (Array.isArray(proposed.genres) && proposed.genres.length) {
      genresInput.value = proposed.genres.join(", ");
    }
  }

  const cover = selectedCover || proposed.cover_url || "";
  if (cover) bookCover.value = cover;
  metadataSource = data.source || proposed.metadata_source || metadataSource;

  const candidates = Array.isArray(data.cover_candidates) ? data.cover_candidates : [];
  if (candidates.length >= 2 && coverChoicesEl) {
    Bibliomia.renderCoverChoices(coverChoicesEl, candidates, bookCover.value, (url) => {
      bookCover.value = url || "";
    });
  }
}

function renderManualMetadataProposal(data) {
  if (!manualMetadataProposal) return;
  const proposed = data.proposed_book || {};
  manualMetadataProposal.replaceChildren();
  manualMetadataProposal.classList.remove("hidden");

  const heading = document.createElement("p");
  heading.className = "metadata-proposal-title";
  heading.textContent = "Proposed metadata — " + sourceLabel(data.source);
  manualMetadataProposal.appendChild(heading);

  const list = document.createElement("dl");
  list.className = "diagnostics-list";
  const rows = [
    ["Title", proposed.title || "(none)"],
    ["Authors", (proposed.authors || []).join(", ") || "(none)"],
    ["Publisher", proposed.publisher || "(none)"],
    ["Published", proposed.published_date || "(none)"],
    ["Series", proposed.series_name ? proposed.series_name + (proposed.series_position ? " #" + proposed.series_position : "") : "(none)"],
    ["Genres", (proposed.genres || []).join(", ") || "(none)"],
    ["Cover", proposed.cover_url || "(none)"],
    ["Description", proposed.description || "(none)"],
  ];
  for (const [label, value] of rows) {
    const dt = document.createElement("dt");
    dt.textContent = label;
    const dd = document.createElement("dd");
    dd.textContent = String(value);
    list.appendChild(dt);
    list.appendChild(dd);
  }
  manualMetadataProposal.appendChild(list);

  const selected = { url: bookCover.value.trim() || proposed.cover_url || "" };
  const coverChoices = document.createElement("div");
  coverChoices.className = "cover-choices";
  manualMetadataProposal.appendChild(coverChoices);
  Bibliomia.renderCoverChoices(
    coverChoices,
    data.cover_candidates || [],
    selected.url,
    (url) => { selected.url = url || ""; }
  );

  const fieldOverrides = {};
  const fieldOptionsContainer = document.createElement("div");
  fieldOptionsContainer.className = "metadata-review-options";
  manualMetadataProposal.appendChild(fieldOptionsContainer);
  Bibliomia.renderFieldOptions(
    fieldOptionsContainer,
    data.metadata_options || [],
    (field, value) => { fieldOverrides[field] = value; },
    { noneLabel: "Don't include" }
  );

  if (data.warnings && data.warnings.length) {
    const warn = document.createElement("p");
    warn.className = "meta";
    warn.textContent = data.warnings.join(" ");
    manualMetadataProposal.appendChild(warn);
  }

  const buttons = document.createElement("div");
  buttons.className = "metadata-proposal-actions";
  const apply = document.createElement("button");
  apply.type = "button";
  apply.textContent = "Apply metadata";
  const cancel = document.createElement("button");
  cancel.type = "button";
  cancel.className = "secondary";
  cancel.textContent = "Cancel";
  buttons.appendChild(apply);
  buttons.appendChild(cancel);
  manualMetadataProposal.appendChild(buttons);

  cancel.addEventListener("click", () => clearManualMetadataProposal());
  apply.addEventListener("click", () => {
    applyManualMetadataToForm(data, selected.url, fieldOverrides);
    clearManualMetadataProposal();
    setManualMetadataStatus("Metadata applied.");
  });
}

async function lookupManualMetadata() {
  if (!manualMetadataLookup) return;
  const title = (bookTitle?.value || "").trim();
  const authors = (bookAuthors?.value || "")
    .split(",")
    .map((name) => name.trim())
    .filter(Boolean);
  if (!title) {
    setManualMetadataStatus("Enter a title first.", true);
    bookTitle?.focus();
    return;
  }
  hideStatus();
  manualMetadataLookup.disabled = true;
  setManualMetadataStatus("Searching metadata by title and author...");
  manualMetadataProposal?.classList.add("hidden");
  manualMetadataProposal?.replaceChildren();
  const result = await Bibliomia.api("v1/books/lookup-metadata", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ title, authors }),
  });
  manualMetadataLookup.disabled = false;
  if (!result.ok) {
    setManualMetadataStatus(result.error, true);
    return;
  }
  const data = result.data || {};
  if (!data.proposed_book) {
    const warnings = Array.isArray(data.warnings) ? data.warnings.join(" ") : "";
    setManualMetadataStatus(warnings || "No metadata found from configured providers.", true);
    return;
  }
  setManualMetadataStatus("");
  renderManualMetadataProposal(data);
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
  clearManualMetadataProposal();
  saveIsbn.value = data.isbn_13 || "";
  metadataSource = book.metadata_source || "manual";
  bookTitle.value = book.title || "";
  bookAuthors.value = (book.authors || []).join(", ");
  bookSubtitle.value = book.subtitle || "";
  bookPublisher.value = book.publisher || "";
  bookPublished.value = book.published_date || "";
  if (bookSeries) bookSeries.value = book.series_name || "";
  if (bookSeriesPosition) bookSeriesPosition.value = book.series_position || "";
  const bookGenres = document.getElementById("book-genres");
  if (bookGenres) bookGenres.value = (book.genres || []).join(", ");
  bookCover.value = book.cover_url || "";
  Bibliomia.renderCoverChoices(
    coverChoicesEl,
    data.cover_candidates || [],
    book.cover_url,
    (url) => { bookCover.value = url; }
  );
  bookDescription.value = book.description || "";
  renderMetadataReview(data.metadata_options || []);
  if (bookReferenceOnly) bookReferenceOnly.checked = !!book.reference_only;
  setOwnerDefault();
  saveInventory.value = "";
  saveNotes.value = "";
  existingCopiesEl.replaceChildren();
  setSaveVisible(true);
  updateSaveBarStatus();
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

manualMetadataLookup?.addEventListener("click", lookupManualMetadata);

manualAddButton?.addEventListener("click", () => {
  stopScan();
  resetScan?.();
  hideStatus();
  resultEl.replaceChildren();
  resultEl.classList.add("hidden");
  if (manualInput) manualInput.value = "";
  showSaveSection({
    book: { metadata_source: "manual" },
    isbn_13: "",
    found_existing: false,
    source: "manual",
    warnings: [],
  });
  saveSection.scrollIntoView({ behavior: "smooth", block: "start" });
  bookTitle.focus();
});

titleSearchForm?.addEventListener("submit", async (event) => {
  event.preventDefault();
  const title = (titleSearchTitle?.value || "").trim();
  const author = (titleSearchAuthor?.value || "").trim();
  if (!title && !author) {
    if (titleSearchStatus) titleSearchStatus.textContent = "Enter a title or author.";
    return;
  }
  if (titleSearchStatus) titleSearchStatus.textContent = "Searching...";
  titleSearchResults?.replaceChildren();
  const params = new URLSearchParams();
  if (title) params.set("title", title);
  if (author) params.set("author", author);
  const result = await Bibliomia.api("v1/books/search?" + params.toString());
  if (!result.ok || !result.data) {
    if (titleSearchStatus) titleSearchStatus.textContent = result.error || "Search failed.";
    return;
  }
  renderTitleSearchResults(result.data);
});

function renderTitleSearchResults(candidates) {
  if (!titleSearchResults) return;
  titleSearchResults.replaceChildren();
  if (!candidates.length) {
    if (titleSearchStatus) titleSearchStatus.textContent = "No matches found. You can still enter the details manually below.";
    return;
  }
  if (titleSearchStatus) titleSearchStatus.textContent = candidates.length + " match(es) found.";
  for (const candidate of candidates) {
    const card = document.createElement("div");
    card.className = "add-result-item";
    const title = document.createElement("h3");
    title.className = "add-result-title";
    title.textContent = candidate.title || "(untitled)";
    card.appendChild(title);

    const meta = document.createElement("p");
    meta.className = "meta";
    meta.textContent = [
      (candidate.authors || []).join(", "),
      candidate.published_date,
      candidate.publisher,
      sourceLabel(candidate.source),
      candidate.isbn_13 ? "ISBN " + candidate.isbn_13 : null,
    ].filter(Boolean).join(" · ");
    card.appendChild(meta);

    if (candidate.description) {
      const desc = document.createElement("p");
      desc.className = "description";
      desc.textContent = candidate.description;
      card.appendChild(desc);
    }

    const use = document.createElement("button");
    use.type = "button";
    use.className = "secondary add-result-use";
    use.textContent = "Use this metadata";
    use.addEventListener("click", () => {
      const data = {
        book: {
          title: candidate.title || "",
          subtitle: candidate.subtitle || null,
          authors: candidate.authors || [],
          genres: candidate.genres || [],
          description: candidate.description || null,
          publisher: candidate.publisher || null,
          published_date: candidate.published_date || null,
          cover_url: candidate.cover_url || null,
          metadata_source: candidate.metadata_source || candidate.source || "manual",
        },
        isbn_13: candidate.isbn_13 || "",
        found_existing: false,
        source: candidate.source,
        warnings: [],
        cover_candidates: candidate.cover_url
          ? [{ url: candidate.cover_url, source: candidate.source, label: candidate.source }]
          : [],
      };
      resultEl.replaceChildren();
      resultEl.classList.remove("hidden");
      prependResultHeading();
      renderBook(data);
      showSaveSection(data);
      if (data.isbn_13) loadExistingCopies(data);
    });
    card.appendChild(use);
    titleSearchResults.appendChild(card);
  }
}

function renderMetadataReview(options) {
  if (!metadataReviewEl || !metadataReviewOptions) return;
  Bibliomia.renderFieldOptions(metadataReviewOptions, options, (field, value) => {
    const book = {};
    Bibliomia.applyFieldToBook(book, field, value);
    if ("title" in book) bookTitle.value = book.title || "";
    if ("subtitle" in book) bookSubtitle.value = book.subtitle || "";
    if ("authors" in book) bookAuthors.value = (book.authors || []).join(", ");
    if ("publisher" in book) bookPublisher.value = book.publisher || "";
    if ("published_date" in book) bookPublished.value = book.published_date || "";
    if ("series_name" in book && bookSeries) bookSeries.value = book.series_name || "";
    if ("series_position" in book && bookSeriesPosition) bookSeriesPosition.value = book.series_position || "";
    if ("description" in book) bookDescription.value = book.description || "";
    if ("genres" in book) {
      const genresInput = document.getElementById("book-genres");
      if (genresInput) genresInput.value = (book.genres || []).join(", ");
    }
    if ("cover_url" in book) bookCover.value = book.cover_url || "";
  }, { noneLabel: "Don't include" });
  const hasOptions = Array.isArray(options) && options.length > 0;
  metadataReviewEl.classList.toggle("hidden", !hasOptions);
  if (!hasOptions) metadataReviewEl.open = false;
}

function populateOwners() {
  if (!saveOwner) return;
  const members = Bibliomia.ownerOptions(ACCESS);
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
  const def = (ACCESS.default_owner_name || "").trim();
  const match = def
    ? Array.from(saveOwner.options).find((o) => o.value.toLowerCase() === def.toLowerCase())
    : null;
  if (match) {
    saveOwner.value = match.value;
  } else {
    saveOwner.selectedIndex = 0;
  }
  updateSaveBarStatus();
}

function showNewLocationStatus(message, isError) {
  if (!newLocationStatus) return;
  newLocationStatus.textContent = message;
  newLocationStatus.className = "banner" + (isError ? " error" : "");
  newLocationStatus.classList.remove("hidden");
}

function hideNewLocationStatus() {
  if (newLocationStatus) newLocationStatus.classList.add("hidden");
}

function showNewLocationPanel() {
  if (!newLocationPanel) return;
  newLocationPanel.classList.remove("hidden");
  hideNewLocationStatus();
  if (newLocationName) newLocationName.focus();
}

function hideNewLocationPanel() {
  if (newLocationPanel) newLocationPanel.classList.add("hidden");
  hideNewLocationStatus();
}

function restorePreviousLocation() {
  if (lastSelectedLocation && Array.from(saveLocation.options).some((o) => o.value === lastSelectedLocation)) {
    saveLocation.value = lastSelectedLocation;
  } else {
    const firstReal = Array.from(saveLocation.options).find((o) => o.value && o.value !== NEW_LOCATION_VALUE);
    saveLocation.value = firstReal ? firstReal.value : "";
  }
}

function slugifyLocationCode(name) {
  const slug = String(name || "")
    .normalize("NFKD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "")
    .slice(0, 80);
  return slug || "location";
}

function uniqueLocationCode(name) {
  const base = slugifyLocationCode(name);
  if (!locationCodes.has(base)) return base;
  let index = 2;
  while (locationCodes.has(base + "-" + index)) index += 1;
  return base + "-" + index;
}

async function createLocation() {
  const name = (newLocationName?.value || "").trim();
  if (!name) {
    showNewLocationStatus("Enter a location name.", true);
    newLocationName?.focus();
    return;
  }
  const typedCode = (newLocationCode?.value || "").trim();
  const code = typedCode || uniqueLocationCode(name);
  createLocationButton.disabled = true;
  hideNewLocationStatus();
  try {
    const result = await Bibliomia.api("v1/locations", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name, code }),
    });
    if (!result.ok) {
      showNewLocationStatus(result.error, true);
      return;
    }
    const location = result.data;
    locationCodes.add(location.code);
    const option = document.createElement("option");
    option.value = String(location.id);
    option.textContent = location.name;
    const createOption = Array.from(saveLocation.options).find((o) => o.value === NEW_LOCATION_VALUE);
    if (createOption) saveLocation.insertBefore(option, createOption);
    else saveLocation.appendChild(option);
    saveLocation.value = String(location.id);
    lastSelectedLocation = saveLocation.value;
    updateSaveBarStatus();
    locationNote.textContent = "Added location: " + location.name;
    if (newLocationName) newLocationName.value = "";
    if (newLocationCode) newLocationCode.value = "";
    hideNewLocationPanel();
  } catch (err) {
    showNewLocationStatus("Could not reach the server.", true);
  } finally {
    createLocationButton.disabled = false;
  }
}

async function loadLocations() {
  try {
    const response = await fetch("v1/locations");
    if (!response.ok) throw new Error("bad status");
    const locations = await response.json();
    locationCodes = new Set(locations.map((location) => location.code));
    saveLocation.replaceChildren();
    for (const location of locations) {
      const option = document.createElement("option");
      option.value = location.id;
      option.textContent = location.name;
      saveLocation.appendChild(option);
    }
    if (ACCESS.can_manage_locations) {
      const createOption = document.createElement("option");
      createOption.value = NEW_LOCATION_VALUE;
      createOption.textContent = "Create new location…";
      saveLocation.appendChild(createOption);
    }
    saveLocation.disabled = locations.length === 0 && !ACCESS.can_manage_locations;
    updateSaveBarStatus();
    locationNote.replaceChildren();
    if (!locations.length) {
      if (ACCESS.can_manage_locations) {
        saveLocation.value = NEW_LOCATION_VALUE;
        showNewLocationPanel();
      } else {
        locationNote.append(document.createTextNode("No locations yet. "));
        const link = document.createElement("a");
        link.href = "locations";
        link.textContent = "Add a location";
        locationNote.appendChild(link);
        locationNote.append(document.createTextNode(" first."));
      }
    }
    lastSelectedLocation = saveLocation.value === NEW_LOCATION_VALUE ? "" : saveLocation.value;
  } catch (err) {
    saveLocation.disabled = true;
    locationNote.textContent = "Could not load locations.";
  }
}

saveLocation.addEventListener("change", () => {
  if (saveLocation.value === NEW_LOCATION_VALUE) {
    showNewLocationPanel();
    updateSaveBarStatus();
    return;
  }
  lastSelectedLocation = saveLocation.value;
  hideNewLocationPanel();
  updateSaveBarStatus();
});

saveOwner?.addEventListener("change", updateSaveBarStatus);

cancelLocationButton?.addEventListener("click", () => {
  hideNewLocationPanel();
  restorePreviousLocation();
});

createLocationButton?.addEventListener("click", createLocation);
for (const input of [newLocationName, newLocationCode]) {
  input?.addEventListener("keydown", (event) => {
    if (event.key === "Enter") {
      event.preventDefault();
      createLocation();
    }
  });
}

saveForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const isbn = saveIsbn.value.trim();
  if (saveLocation.value === NEW_LOCATION_VALUE) {
    showError("Create or select a location first.");
    return;
  }
  const locationId = Number(saveLocation.value);
  const ownerName = saveOwner.value.trim();
  if (!bookTitle.value.trim()) {
    showError("Title is required.");
    return;
  }
  if (!locationId) {
    showError("Location is required.");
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
    isbn: isbn || null,
    location_id: locationId,
    owner_name: ownerName,
    inventory_code: saveInventory.value.trim() || null,
    notes: saveNotes.value.trim() || null,
    book: {
      title: bookTitle.value.trim(),
      subtitle: bookSubtitle.value.trim() || null,
      authors,
      genres,
      reference_only: !!(bookReferenceOnly && bookReferenceOnly.checked),
      publisher: bookPublisher.value.trim() || null,
      published_date: bookPublished.value.trim() || null,
      series_name: (bookSeries?.value || "").trim() || null,
      series_position: (bookSeriesPosition?.value || "").trim() || null,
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
  setSaveVisible(false);
  clearManualMetadataProposal();
  resultEl.classList.add("hidden");
  resultEl.replaceChildren();
});

accessReady.then(() => loadLocations());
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