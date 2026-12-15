Bibliomia.initAccess();
const manualForm = document.getElementById("manual-form");
const manualInput = document.getElementById("manual-input");
const resultEl = document.getElementById("result");
const summaryEl = document.getElementById("summary");

const showStatus = Bibliomia.showStatus;
const showError = Bibliomia.showError;
const hideStatus = Bibliomia.hideStatus;

const { stop: stopScan } = Bibliomia.setupScanner(processBarcode);

let activeLoansByCopy = {};
let currentCopies = [];

manualForm.addEventListener("submit", (event) => {
  event.preventDefault();
  const value = manualInput.value.trim();
  if (!value) return;
  stopScan();
  processBarcode(value);
});

async function loadActiveLoans() {
  const result = await Bibliomia.api("v1/loans/active");
  if (!result.ok) return;
  activeLoansByCopy = {};
  for (const loan of result.data || []) {
    activeLoansByCopy[loan.copy_id] = loan;
  }
}

async function processBarcode(text) {
  hideStatus();
  manualInput.value = "";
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
        : "Enter the printed ISBN to return a book.";
    card.appendChild(paragraph);
    resultEl.appendChild(card);
    resultEl.classList.remove("hidden");
    return;
  }

  await loadActiveLoans();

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
  currentCopies = copies;
  const checked = copies.filter((copy) => activeLoansByCopy[copy.id]);

  if (!copies.length) {
    const card = document.createElement("div");
    card.className = "card warning";
    const title = document.createElement("p");
    title.className = "card-title";
    title.textContent = "No copies of this book in the catalog";
    card.appendChild(title);
    resultEl.appendChild(card);
    resultEl.classList.remove("hidden");
    return;
  }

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

  if (!checked.length) {
    const paragraph = document.createElement("p");
    paragraph.className = "all-in";
    paragraph.textContent = "All copies of this edition are on the shelf — nothing to return.";
    resultEl.appendChild(paragraph);
    resultEl.classList.remove("hidden");
    return;
  }

  for (const copy of checked) {
    const loan = activeLoansByCopy[copy.id];
    const row = document.createElement("div");
    row.className = "copy-row";
    const info = document.createElement("div");
    info.className = "copy-info";
    const borrower = document.createElement("p");
    borrower.textContent =
      "Out to " +
      (loan.borrower ? loan.borrower.display_name : "unknown") +
      " since " +
      new Date(loan.checked_out_at).toLocaleDateString();
    info.appendChild(borrower);
    const location = document.createElement("p");
    location.className = "copy-status";
    location.textContent = "Store at " + (copy.location ? copy.location.name : "its location");
    info.appendChild(location);

    const button = document.createElement("button");
    button.className = "return-button";
    button.type = "button";
    button.textContent = "Return";
    button.addEventListener("click", () => returnLoan(loan, copy));

    row.appendChild(info);
    row.appendChild(button);
    resultEl.appendChild(row);
  }

  resultEl.classList.remove("hidden");
}

async function returnLoan(loan, copy) {
  const result = await Bibliomia.api("v1/loans/" + loan.id + "/return", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: "{}",
  });
  if (!result.ok) {
    showError(result.error);
    return;
  }
  const locationName = copy.location ? copy.location.name : "its location";
  showStatus("Returned. Reshelve at " + locationName + ".");
  delete activeLoansByCopy[copy.id];
  currentCopies = currentCopies.filter((item) => item.id !== copy.id);
  const stillChecked = currentCopies.some((item) => activeLoansByCopy[item.id]);
  if (!stillChecked) {
    resultEl.classList.add("hidden");
    resultEl.replaceChildren();
  }
  Bibliomia.loadSummary(summaryEl);
}

Bibliomia.loadSummary(summaryEl);