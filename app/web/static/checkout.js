Bibliomia.initAccess();
const borrowerName = document.getElementById("borrower-name");
const borrowerPhone = document.getElementById("borrower-phone");
const borrowerEmail = document.getElementById("borrower-email");
const suggestionsEl = document.getElementById("borrower-suggestions");
const manualForm = document.getElementById("manual-form");
const manualInput = document.getElementById("manual-input");
const dueSection = document.getElementById("due-section");
const dueInput = document.getElementById("due-input");
const resultEl = document.getElementById("result");
const summaryEl = document.getElementById("summary");

const showStatus = Bibliomia.showStatus;
const showError = Bibliomia.showError;
const hideStatus = Bibliomia.hideStatus;

const { stop: stopScan } = Bibliomia.setupScanner(processBarcode);

let currentCopies = [];

manualForm.addEventListener("submit", (event) => {
  event.preventDefault();
  const value = manualInput.value.trim();
  if (!value) return;
  stopScan();
  processBarcode(value);
});

async function processBarcode(text) {
  hideStatus();
  manualInput.value = "";
  dueSection.classList.add("hidden");
  dueInput.value = "";
  resultEl.classList.add("hidden");
  resultEl.replaceChildren();

  const resolved = await Bibliomia.api("v1/books/resolve", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ isbn: text }),
  });
  if (!resolved.ok) {
    showError(resolved.error);
    return;
  }
  if (!resolved.data.isbn_13) {
    const card = document.createElement("div");
    card.className = "card warning";
    const title = document.createElement("p");
    title.className = "card-title";
    title.textContent = "That barcode isn't an ISBN";
    card.appendChild(title);
    const paragraph = document.createElement("p");
    paragraph.textContent =
      resolved.data.warnings && resolved.data.warnings.length
        ? resolved.data.warnings.join(" ")
        : "Enter the printed ISBN to check out a book.";
    card.appendChild(paragraph);
    resultEl.appendChild(card);
    resultEl.classList.remove("hidden");
    return;
  }

  const copiesResult = await Bibliomia.api(
    "v1/copies?isbn=" + encodeURIComponent(resolved.data.isbn_13)
  );
  if (!copiesResult.ok) {
    showError(copiesResult.error);
    return;
  }
  renderCopies(resolved.data, copiesResult.data || []);
}

function renderCopies(resolved, copies) {
  resultEl.replaceChildren();
  if (!copies.length) {
    const card = document.createElement("div");
    card.className = "card warning";
    const title = document.createElement("p");
    title.className = "card-title";
    title.textContent = "No copies in your catalog yet";
    card.appendChild(title);
    const paragraph = document.createElement("p");
    paragraph.textContent = "Add this book first, then come back to check it out.";
    card.appendChild(paragraph);
    if (document.body.dataset.role === "admin") {
      const link = document.createElement("a");
      link.href = "./";
      link.textContent = "Add a copy";
      card.appendChild(link);
    }
    resultEl.appendChild(card);
    resultEl.classList.remove("hidden");
    return;
  }

  currentCopies = copies;
  const edition = document.createElement("div");
  edition.className = "card";
  const heading = document.createElement("div");
  heading.className = "heading";
  edition.appendChild(heading);
  const title = document.createElement("h2");
  title.textContent = resolved.book ? resolved.book.title : "This book";
  heading.appendChild(title);
  if (resolved.isbn_13) {
    const meta = document.createElement("p");
    meta.className = "meta";
    meta.textContent = "ISBN-13 " + resolved.isbn_13;
    heading.appendChild(meta);
  }
  resultEl.appendChild(edition);

  for (const copy of copies) {
    const row = document.createElement("div");
    row.className = "copy-row";
    const info = document.createElement("div");
    info.className = "copy-info";
    const location = document.createElement("p");
    location.textContent =
      (copy.location ? copy.location.name : "No location") +
      (copy.inventory_code ? " · inventory " + copy.inventory_code : "");
    info.appendChild(location);
    const status = document.createElement("p");
    status.className = "copy-status";
    status.textContent = copy.status;
    info.appendChild(status);

    if (copy.status === "available") {
      const button = document.createElement("button");
      button.className = "checkout-button";
      button.type = "button";
      button.textContent = "Check out";
      button.addEventListener("click", () => checkoutCopy(copy));
      row.appendChild(info);
      row.appendChild(button);
    } else {
      status.textContent = "Not available (" + copy.status + ")";
      row.appendChild(info);
    }
    resultEl.appendChild(row);
  }

  dueSection.classList.remove("hidden");
  resultEl.classList.remove("hidden");
}

async function checkoutCopy(copy) {
  const displayName = borrowerName.value.trim();
  if (!displayName) {
    showError("Enter the borrower's name first.");
    return;
  }
  const result = await Bibliomia.api("v1/loans", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      copy_id: copy.id,
      borrower: {
        display_name: displayName,
        phone: borrowerPhone.value.trim() || null,
        email: borrowerEmail.value.trim() || null,
      },
      due_at: dueInput.value || null,
    }),
  });
  if (!result.ok) {
    showError(result.error);
    return;
  }
  const borrower = result.data.borrower
    ? result.data.borrower.display_name
    : displayName;
  showStatus("Checked out to " + borrower + ". Scan another.");
  dueSection.classList.add("hidden");
  dueInput.value = "";
  resultEl.classList.add("hidden");
  resultEl.replaceChildren();
  if (borrowerName.value.trim() === displayName) {
    localStorage.setItem("bibliomia.last_borrower", displayName);
  }
  Bibliomia.loadSummary(summaryEl);
}

const SUGGEST_DEBOUNCE_MS = 250;
let suggestTimer = null;

borrowerName.addEventListener("input", () => {
  if (suggestTimer) window.clearTimeout(suggestTimer);
  suggestTimer = window.setTimeout(fetchSuggestions, SUGGEST_DEBOUNCE_MS);
});

async function fetchSuggestions() {
  const query = borrowerName.value.trim();
  if (!query) {
    suggestionsEl.replaceChildren();
    return;
  }
  const result = await Bibliomia.api("v1/borrowers?q=" + encodeURIComponent(query));
  if (!result.ok) return;
  suggestionsEl.replaceChildren();
  const borrowers = (result.data || []).slice(0, 5);
  for (const borrower of borrowers) {
    const contact = [borrower.phone, borrower.email].filter(Boolean).join(" · ");
    const button = document.createElement("button");
    button.type = "button";
    button.className = "suggestion";
    button.textContent = borrower.display_name + (contact ? " — " + contact : "");
    button.addEventListener("click", () => {
      borrowerName.value = borrower.display_name;
      if (borrower.phone) borrowerPhone.value = borrower.phone;
      if (borrower.email) borrowerEmail.value = borrower.email;
      suggestionsEl.replaceChildren();
    });
    suggestionsEl.appendChild(button);
  }
}

const previousName = localStorage.getItem("bibliomia.last_borrower");
if (previousName) borrowerName.value = previousName;

Bibliomia.loadSummary(summaryEl);