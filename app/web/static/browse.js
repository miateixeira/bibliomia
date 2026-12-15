Bibliomia.initAccess();
const searchForm = document.getElementById("search-form");
const searchInput = document.getElementById("search-input");
const booksList = document.getElementById("books-list");
const detailEl = document.getElementById("book-detail");

const showError = Bibliomia.showError;
const hideStatus = Bibliomia.hideStatus;

let debounceTimer = null;

searchForm.addEventListener("submit", (event) => {
  event.preventDefault();
  clearTimeout(debounceTimer);
  loadBooks(searchInput.value.trim());
});

searchInput.addEventListener("input", () => {
  clearTimeout(debounceTimer);
  debounceTimer = setTimeout(() => loadBooks(searchInput.value.trim()), 250);
});

async function loadBooks(query) {
  hideStatus();
  const path = "v1/books" + (query ? "?q=" + encodeURIComponent(query) : "");
  const result = await Bibliomia.api(path);
  if (!result.ok) {
    showError(result.error);
    return;
  }
  renderBooks(result.data || [], query);
}

function renderBooks(books, query) {
  detailEl.classList.add("hidden");
  detailEl.replaceChildren();
  booksList.replaceChildren();
  booksList.classList.toggle("book-grid", books.length > 0);
  if (!books.length) {
    booksList.appendChild(emptyMessage(query));
    return;
  }
  for (const book of books) {
    booksList.appendChild(bookCard(book));
  }
}

function emptyMessage(query) {
  const card = document.createElement("div");
  card.className = "card warning";
  const title = document.createElement("p");
  title.className = "card-title";
  title.textContent = query ? "No matches" : "No books yet";
  card.appendChild(title);
  const paragraph = document.createElement("p");
  paragraph.textContent = query
    ? "Try a different search."
    : "Add a book with the scanner to see it here.";
  card.appendChild(paragraph);
  if (!query && document.body.dataset.role === "admin") {
    const link = document.createElement("a");
    link.href = "./";
    link.textContent = "Add a copy";
    card.appendChild(link);
  }
  return card;
}

function bookCard(book) {
  const card = document.createElement("div");
  card.className = "book-card";
  card.dataset.bookId = String(book.id);
  card.setAttribute("role", "button");
  card.setAttribute("tabindex", "0");
  card.setAttribute("aria-label", "Show copies of " + book.title);

  const cover = document.createElement("img");
  cover.className = "book-cover";
  cover.alt = "";
  cover.loading = "lazy";
  if (book.cover_url) {
    cover.src = book.cover_url;
    cover.addEventListener("error", () => cover.classList.add("hidden"));
  } else {
    cover.classList.add("hidden");
  }
  card.appendChild(cover);

  const title = document.createElement("p");
  title.className = "book-card-title";
  title.textContent = book.title;
  card.appendChild(title);

  const authors = document.createElement("p");
  authors.className = "book-card-authors";
  authors.textContent = (book.authors || []).join(", ");
  card.appendChild(authors);

  card.addEventListener("click", () => toggleDetail(book));
  card.addEventListener("keydown", (event) => {
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      toggleDetail(book);
    }
  });
  return card;
}

function toggleDetail(book) {
  if (detailEl.dataset.bookId === String(book.id)) {
    detailEl.classList.add("hidden");
    detailEl.dataset.bookId = "";
    return;
  }
  showBookDetail(book);
}

async function showBookDetail(book) {
  detailEl.classList.remove("hidden");
  detailEl.dataset.bookId = String(book.id);
  detailEl.replaceChildren();

  const heading = document.createElement("h2");
  heading.textContent = book.title;
  detailEl.appendChild(heading);

  const result = await Bibliomia.api("v1/copies?book_id=" + book.id);
  if (!result.ok) {
    showError(result.error);
    return;
  }
  const copies = result.data || [];
  if (!copies.length) {
    const paragraph = document.createElement("p");
    paragraph.className = "meta";
    paragraph.textContent = "No copies in the catalog.";
    detailEl.appendChild(paragraph);
    return;
  }
  for (const copy of copies) {
    detailEl.appendChild(copyRow(copy));
  }
}

function copyRow(copy) {
  const row = document.createElement("div");
  row.className = "copy-row";
  const info = document.createElement("div");
  const location = document.createElement("p");
  location.textContent =
    (copy.location ? copy.location.name : "No location") +
    (copy.inventory_code ? " · inventory " + copy.inventory_code : "") +
    (copy.owner_name ? " · " + copy.owner_name : "");
  info.appendChild(location);
  const status = document.createElement("p");
  status.className = "copy-status";
  status.textContent = copy.status;
  info.appendChild(status);
  row.appendChild(info);
  return row;
}

loadBooks("");
Bibliomia.loadSummary(document.getElementById("summary"));