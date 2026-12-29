Bibliomia.initAccess().then((access) => {
  initLibrary(access);
});

function initLibrary(access) {
  let locationsCache = [];
  let activeSeries = "";
  let activeAuthor = "";
  let authorsCache = [];
  let genresBrowseCache = [];

  // Reset any form values restored by the browser so the Library always opens unfiltered.
  function resetFilters() {
    const ids = ["search-input", "filter-location", "filter-availability", "filter-owner", "filter-genre", "sort-by"];
    for (const id of ids) {
      const el = document.getElementById(id);
      if (!el) continue;
      el.value = id === "sort-by" ? "title" : "";
    }
    activeSeries = "";
    activeAuthor = "";
    renderActiveFilters();
  }

  const searchForm = document.getElementById("search-form");
  const searchInput = document.getElementById("search-input");
  const booksList = document.getElementById("books-list");
  const locationFilter = document.getElementById("filter-location");
  const availabilityFilter = document.getElementById("filter-availability");
  const ownerFilter = document.getElementById("filter-owner");
  const genreFilter = document.getElementById("filter-genre");
  const sortBy = document.getElementById("sort-by");
  const clearFilters = document.getElementById("clear-filters");
  const menuButton = document.getElementById("menu-button");
  const headerMenu = document.getElementById("header-menu");
  const scanOpenButton = document.getElementById("scan-open-button");
  const manualForm = document.getElementById("manual-form");
  const manualInput = document.getElementById("manual-input");
  const scanResult = document.getElementById("scan-result");
  const scanStatus = document.getElementById("scan-status");
  const bookDetail = document.getElementById("book-detail");
  const bookSheetTitle = document.getElementById("book-sheet-title");
  const viewToggle = document.getElementById("view-toggle");
  const densitySelect = document.getElementById("density-select");
  const resultCount = document.getElementById("result-count");
  const browseToggle = document.getElementById("browse-toggle");
  const filtersToggle = document.getElementById("filters-toggle");
  const filtersPanel = document.getElementById("filters-panel");
  const filterCountEl = document.getElementById("filter-count");
  const activeLoansOpen = document.getElementById("active-loans-open");
  const activeLoansList = document.getElementById("active-loans-list");
  const activeLoansStatus = document.getElementById("active-loans-status");
  const activeLoansSummary = document.getElementById("active-loans-summary");
  const ownerSettingsOpen = document.getElementById("owner-settings-open");
  const ownerSettingsList = document.getElementById("owner-settings-list");
  const ownerSettingsStatus = document.getElementById("owner-settings-status");
  const ownerSettingsNote = document.getElementById("owner-settings-note");
  const ownerSettingsSave = document.getElementById("owner-settings-save");
  const ownerSettingsReset = document.getElementById("owner-settings-reset");
  const ownerSettingsSelectAll = document.getElementById("owner-settings-select-all");
  const ownerSettingsClear = document.getElementById("owner-settings-clear");

  const VIEW_STORAGE_KEY = "bibliomia.library.view";
  const DENSITY_STORAGE_PREFIX = "bibliomia.library.density.";
  const BROWSE_STORAGE_KEY = "bibliomia.library.browse";
  const VIEWS = ["grid", "list"];
  const DENSITIES = ["compact", "comfortable", "expanded"];
  const BROWSE_MODES = ["library", "authors", "genres"];
  const SORTS = ["title", "author", "series", "recently_added", "recent_activity"];
  const AVAILABILITIES = ["available", "checked_out"];
  const densities = { grid: "comfortable", list: "comfortable" };
  let currentView = "grid";
  let currentBrowse = "library";

  function readStorage(key, fallback, allowed) {
    try {
      const value = window.localStorage.getItem(key);
      if (value && (!allowed || allowed.includes(value))) return value;
    } catch (err) {
      // localStorage can be unavailable; fall back to defaults.
    }
    return fallback;
  }

  function writeStorage(key, value) {
    try { window.localStorage.setItem(key, value); } catch (err) { /* best effort */ }
  }

  function applyViewMode() {
    if (!booksList) return;
    booksList.classList.remove(...VIEWS.map((view) => "view-" + view));
    booksList.classList.remove(...DENSITIES.map((density) => "density-" + density));
    booksList.classList.add("view-" + currentView, "density-" + densities[currentView]);
    viewToggle?.querySelectorAll("[data-view]").forEach((button) => {
      button.setAttribute("aria-pressed", button.dataset.view === currentView ? "true" : "false");
    });
    if (densitySelect) densitySelect.value = densities[currentView];
    writeStorage(VIEW_STORAGE_KEY, currentView);
    writeStorage(DENSITY_STORAGE_PREFIX + currentView, densities[currentView]);
  }

  function applyBrowseMode() {
    browseToggle?.querySelectorAll("[data-browse]").forEach((button) => {
      button.setAttribute("aria-pressed", button.dataset.browse === currentBrowse ? "true" : "false");
    });
    if (searchInput) {
      searchInput.placeholder = currentBrowse === "authors"
        ? "Search authors"
        : currentBrowse === "genres"
          ? "Search genres"
          : "Title, author, ISBN, publisher";
    }
    const filters = document.getElementById("filters");
    if (filters) filters.classList.toggle("hidden", currentBrowse !== "library");
    if (sortBy) sortBy.disabled = currentBrowse !== "library";
    if (currentBrowse !== "library") {
      document.getElementById("active-filters")?.classList.add("hidden");
    } else {
      renderActiveFilters();
    }
    writeStorage(BROWSE_STORAGE_KEY, currentBrowse);
  }

  function readStateFromUrl() {
    const params = new URLSearchParams(window.location.search);
    const state = {};
    const q = params.get("q");
    if (q) state.q = q;
    for (const key of ["location", "owner", "genre", "author", "series"]) {
      const value = params.get(key);
      if (value) state[key] = value;
    }
    const availability = params.get("availability");
    if (AVAILABILITIES.includes(availability)) state.availability = availability;
    const sort = params.get("sort");
    if (SORTS.includes(sort)) state.sort = sort;
    const browse = params.get("browse");
    if (BROWSE_MODES.includes(browse)) state.browse = browse;
    return state;
  }

  function buildStateParams() {
    const params = new URLSearchParams();
    const q = (searchInput?.value || "").trim();
    if (q) params.set("q", q);
    if (locationFilter?.value) params.set("location", locationFilter.value);
    if (availabilityFilter?.value) params.set("availability", availabilityFilter.value);
    if (ownerFilter?.value) params.set("owner", ownerFilter.value);
    if (genreFilter?.value) params.set("genre", genreFilter.value);
    if (activeAuthor) params.set("author", activeAuthor);
    if (activeSeries) params.set("series", activeSeries);
    if (sortBy?.value && sortBy.value !== "title") params.set("sort", sortBy.value);
    if (currentBrowse !== "library") params.set("browse", currentBrowse);
    const book = new URLSearchParams(window.location.search).get("book");
    if (book) params.set("book", book);
    return params;
  }

  function syncUrlState(mode) {
    const params = buildStateParams();
    const qs = params.toString();
    const next = window.location.pathname + (qs ? "?" + qs : "") + window.location.hash;
    const current = window.location.pathname + window.location.search + window.location.hash;
    if (next === current) return;
    if (mode === "replace") {
      window.history.replaceState(null, "", next);
    } else {
      window.history.pushState(null, "", next);
    }
  }

  function applyStateToControls(state) {
    state = state || {};
    if (searchInput) searchInput.value = state.q || "";
    if (availabilityFilter) availabilityFilter.value = state.availability || "";
    if (sortBy) sortBy.value = state.sort || "title";
    activeAuthor = state.author || "";
    activeSeries = state.series || "";
    if (locationFilter) {
      locationFilter.value = "";
      if (state.location) {
        const match = Array.from(locationFilter.options).find((o) => o.value === String(state.location));
        if (match) locationFilter.value = match.value;
      }
    }
    if (ownerFilter) {
      ownerFilter.value = "";
      if (state.owner) {
        const match = Array.from(ownerFilter.options).find((o) => o.value === state.owner);
        if (match) ownerFilter.value = match.value;
      }
    }
    if (genreFilter) {
      genreFilter.value = "";
      if (state.genre) ensureSelectOption(genreFilter, state.genre);
    }
    currentBrowse = state.browse && BROWSE_MODES.includes(state.browse) ? state.browse : "library";
  }

  function applyPendingUrlSelections() {
    if (pendingUrlState.location && locationFilter) {
      const match = Array.from(locationFilter.options).find((o) => o.value === String(pendingUrlState.location));
      locationFilter.value = match ? match.value : "";
    }
    if (pendingUrlState.owner && ownerFilter) {
      const match = Array.from(ownerFilter.options).find((o) => o.value === pendingUrlState.owner);
      ownerFilter.value = match ? match.value : "";
    }
    if (pendingUrlState.genre && genreFilter) {
      ensureSelectOption(genreFilter, pendingUrlState.genre);
    }
  }

  let pendingUrlState = {};

  currentView = readStorage(VIEW_STORAGE_KEY, "grid", VIEWS);
  for (const view of VIEWS) {
    densities[view] = readStorage(DENSITY_STORAGE_PREFIX + view, "comfortable", DENSITIES);
  }
  pendingUrlState = readStateFromUrl();
  currentBrowse = pendingUrlState.browse || readStorage(BROWSE_STORAGE_KEY, "library", BROWSE_MODES);
  if (searchInput) searchInput.value = pendingUrlState.q || "";
  if (availabilityFilter) availabilityFilter.value = pendingUrlState.availability || "";
  if (sortBy) sortBy.value = pendingUrlState.sort || "title";
  activeAuthor = pendingUrlState.author || "";
  activeSeries = pendingUrlState.series || "";
  applyViewMode();
  applyBrowseMode();

  browseToggle?.querySelectorAll("[data-browse]").forEach((button) => {
    button.addEventListener("click", () => {
      currentBrowse = button.dataset.browse;
      if (searchInput) searchInput.value = "";
      applyBrowseMode();
      syncUrlState("push");
      loadBrowse();
    });
  });

  viewToggle?.querySelectorAll("[data-view]").forEach((button) => {
    button.addEventListener("click", () => {
      currentView = button.dataset.view;
      applyViewMode();
    });
  });
  densitySelect?.addEventListener("change", () => {
    densities[currentView] = densitySelect.value;
    applyViewMode();
  });

  Bibliomia.wireSheet("scan-sheet");
  Bibliomia.wireSheet("book-sheet");
  Bibliomia.wireSheet("manage-copies-sheet");
  Bibliomia.wireSheet("active-loans-sheet");
  Bibliomia.wireSheet("owner-settings-sheet");

  const manageCopiesOpen = document.getElementById("manage-copies-open");
  const manageList = document.getElementById("manage-copies-list");
  const manageLocation = document.getElementById("manage-copies-location");
  const manageResult = document.getElementById("manage-result");
  const manageSelectAll = document.getElementById("manage-select-all");
  const manageClear = document.getElementById("manage-clear-selected");
  const manageMove = document.getElementById("manage-move-selected");
  const manageRemove = document.getElementById("manage-remove-selected");
  const manageRemoveConfirmation = document.getElementById("manage-remove-confirmation");
  const manageRemoveConfirmText = document.getElementById("manage-remove-confirm-text");
  const manageRemoveConfirm = document.getElementById("manage-remove-confirm");
  const manageRemoveCancel = document.getElementById("manage-remove-cancel");
  let pendingManageRemoveIds = [];
  const normalizeGenresButton = document.getElementById("normalize-genres");

  normalizeGenresButton?.addEventListener("click", async () => {
    headerMenu?.classList.add("hidden");
    normalizeGenresButton.disabled = true;
    const result = await Bibliomia.api("v1/books/normalize-genres", { method: "POST" });
    normalizeGenresButton.disabled = false;
    if (!result.ok) { Bibliomia.showError(result.error); return; }
    Bibliomia.showStatus(
      "Genres cleaned for " + result.data.updated_books + " of " + result.data.total_books + " book(s)."
    );
    await loadGenres();
    await loadBooks();
  });

  function hideManageRemoveConfirmation() {
    pendingManageRemoveIds = [];
    manageRemoveConfirmation?.classList.add("hidden");
    if (manageRemoveConfirmText) manageRemoveConfirmText.textContent = "";
  }

  function showManageRemoveConfirmation(ids) {
    if (!manageRemoveConfirmation) return;
    pendingManageRemoveIds = ids.slice();
    if (manageRemoveConfirmText) {
      manageRemoveConfirmText.textContent =
        "Remove " + ids.length + " selected " + (ids.length === 1 ? "copy" : "copies")
        + " from the library? Checked-out copies will be skipped. Removing a book's last copy also deletes the book record, and removed copies lose their loan history. This cannot be undone.";
    }
    manageRemoveConfirmation.classList.remove("hidden");
    manageRemoveCancel?.focus({ preventScroll: true });
  }

  manageCopiesOpen?.addEventListener("click", async () => {
    headerMenu?.classList.add("hidden");
    manageCopiesOpen.setAttribute("aria-expanded", "false");
    hideManageRemoveConfirmation();
    Bibliomia.openSheet("manage-copies-sheet", menuButton);
    await loadManageCopies();
  });
  manageSelectAll?.addEventListener("click", () => {
    hideManageRemoveConfirmation();
    manageList?.querySelectorAll("input[type=checkbox]").forEach((cb) => { cb.checked = true; });
  });
  manageClear?.addEventListener("click", () => {
    hideManageRemoveConfirmation();
    manageList?.querySelectorAll("input[type=checkbox]").forEach((cb) => { cb.checked = false; });
  });
  manageList?.addEventListener("change", () => hideManageRemoveConfirmation());
  manageMove?.addEventListener("click", async () => {
    hideManageRemoveConfirmation();
    const ids = selectedManageIds();
    if (!ids.length) { showManageMessage("Select at least one copy.", true); return; }
    const locationId = Number(manageLocation?.value);
    if (!locationId) { showManageMessage("Select a location.", true); return; }
    const result = await Bibliomia.api("v1/copies/bulk-move", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ copy_ids: ids, location_id: locationId }),
    });
    if (!result.ok) { showManageMessage(result.error, true); return; }
    showBulkResult(result.data, "Moved");
    await loadManageCopies();
    await loadBooks();
    Bibliomia.loadSummary(document.getElementById("summary"));
  });
  manageRemove?.addEventListener("click", () => {
    const ids = selectedManageIds();
    if (!ids.length) { showManageMessage("Select at least one copy.", true); return; }
    showManageRemoveConfirmation(ids);
  });
  manageRemoveCancel?.addEventListener("click", () => {
    hideManageRemoveConfirmation();
    manageRemove?.focus({ preventScroll: true });
  });
  manageRemoveConfirm?.addEventListener("click", async () => {
    const ids = pendingManageRemoveIds.slice();
    if (!ids.length) { hideManageRemoveConfirmation(); return; }
    if (manageRemoveConfirm) manageRemoveConfirm.disabled = true;
    const result = await Bibliomia.api("v1/copies/bulk-delete", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ copy_ids: ids }),
    });
    if (manageRemoveConfirm) manageRemoveConfirm.disabled = false;
    hideManageRemoveConfirmation();
    if (!result.ok) { showManageMessage(result.error, true); manageRemove?.focus(); return; }
    showBulkResult(result.data, "Removed");
    if (result.data && result.data.deleted_book_ids && result.data.deleted_book_ids.length) {
      await loadGenres();
    }
    await loadManageCopies();
    await loadBooks();
    Bibliomia.loadSummary(document.getElementById("summary"));
  });

  function selectedManageIds() {
    if (!manageList) return [];
    return [...manageList.querySelectorAll("input[type=checkbox]:checked")].map((cb) => Number(cb.value));
  }

  function showManageMessage(message, isError) {
    if (!manageResult) return;
    manageResult.textContent = message;
    manageResult.className = "banner" + (isError ? " error" : "");
    manageResult.classList.remove("hidden");
  }

  function showBulkResult(data, verb) {
    const succeeded = (data.succeeded || []).length;
    const failed = data.failed || [];
    let message = verb + " " + succeeded + " copy(ies).";
    if (failed.length) {
      message += " " + failed.length + " could not be processed: "
        + failed.map((f) => "#" + f.copy_id + " (" + f.detail + ")").join("; ") + ".";
    }
    if (data.deleted_book_ids && data.deleted_book_ids.length) {
      message += " " + data.deleted_book_ids.length + " book record(s) deleted because no copies remain.";
    }
    showManageMessage(message, failed.length > 0);
  }

  async function loadManageCopies() {
    if (!manageList) return;
    manageList.replaceChildren();
    const loading = document.createElement("p");
    loading.className = "state-message";
    loading.textContent = "Loading copies...";
    manageList.appendChild(loading);
    const copiesRes = await Bibliomia.api("v1/copies");
    if (!copiesRes.ok) {
      manageList.replaceChildren();
      showManageMessage(copiesRes.error, true);
      const retry = document.createElement("button");
      retry.type = "button";
      retry.className = "secondary";
      retry.textContent = "Try again";
      retry.addEventListener("click", () => loadManageCopies());
      manageList.appendChild(retry);
      return;
    }
    const copies = copiesRes.data || [];
    manageList.replaceChildren();
    if (!copies.length) {
      const empty = document.createElement("p");
      empty.className = "state-message";
      empty.textContent = "No copies in the library.";
      manageList.appendChild(empty);
    }
    for (const copy of copies) {
      const label = document.createElement("label");
      label.className = "manage-copy-row";
      const cb = document.createElement("input");
      cb.type = "checkbox";
      cb.value = String(copy.id);
      label.appendChild(cb);
      const text = document.createElement("span");
      text.className = "manage-copy-text";
      const title = document.createElement("span");
      title.className = "manage-copy-title";
      title.textContent = copy.book ? copy.book.title : "(unknown book)";
      text.appendChild(title);
      const copyStatus = copy.status === "checked_out"
        ? "Checked out"
        : copy.status === "available"
          ? "Available"
          : (copy.status || "Unknown");
      const meta = document.createElement("span");
      meta.className = "manage-copy-meta";
      meta.textContent = [
        copy.location ? copy.location.name : "No location",
        copy.owner_name || "",
        copy.inventory_code || "",
        copyStatus,
      ].filter(Boolean).join(" · ");
      text.appendChild(meta);
      label.appendChild(text);
      manageList.appendChild(label);
    }
    await loadManageLocations();
  }

  async function loadManageLocations() {
    if (!manageLocation) return;
    const result = await Bibliomia.api("v1/locations");
    if (!result.ok) return;
    locationsCache = result.data || [];
    const previous = manageLocation.value;
    manageLocation.replaceChildren();
    for (const loc of locationsCache) {
      const opt = document.createElement("option");
      opt.value = String(loc.id);
      opt.textContent = loc.name;
      manageLocation.appendChild(opt);
    }
    if (previous && locationsCache.some((l) => String(l.id) === previous)) manageLocation.value = previous;
  }

  function hideActiveLoansMessage() {
    if (activeLoansStatus) activeLoansStatus.classList.add("hidden");
  }

  function showActiveLoansMessage(message, isError) {
    if (!activeLoansStatus) return;
    activeLoansStatus.textContent = message;
    activeLoansStatus.className = "banner" + (isError ? " error" : "");
    activeLoansStatus.classList.remove("hidden");
  }

  function formatLoanDate(value) {
    if (!value) return "";
    const date = new Date(value);
    if (Number.isNaN(date.getTime())) return String(value);
    return date.toLocaleDateString();
  }

  function loanTime(value) {
    if (!value) return null;
    const time = new Date(value).getTime();
    return Number.isNaN(time) ? null : time;
  }

  function sortActiveLoans(loans) {
    return [...loans].sort((a, b) => {
      if (!!a.is_overdue !== !!b.is_overdue) return a.is_overdue ? -1 : 1;
      const aDue = loanTime(a.due_at);
      const bDue = loanTime(b.due_at);
      if (aDue !== bDue) {
        if (aDue == null) return 1;
        if (bDue == null) return -1;
        return aDue - bDue;
      }
      const aOut = loanTime(a.checked_out_at) || 0;
      const bOut = loanTime(b.checked_out_at) || 0;
      return bOut - aOut;
    });
  }

  function showLoanReturnConfirm(area, loan, title, borrowerName, locationName) {
    area.replaceChildren();
    area.classList.remove("hidden");
    const prompt = document.createElement("p");
    prompt.className = "meta";
    prompt.textContent = "Return \"" + title + "\" from " + borrowerName + "? Reshelve at " + locationName + ".";
    area.appendChild(prompt);
    const buttons = document.createElement("div");
    buttons.className = "row";
    const confirm = document.createElement("button");
    confirm.type = "button";
    confirm.textContent = "Confirm return";
    const cancel = document.createElement("button");
    cancel.type = "button";
    cancel.className = "secondary";
    cancel.textContent = "Cancel";
    buttons.appendChild(confirm);
    buttons.appendChild(cancel);
    area.appendChild(buttons);
    cancel.addEventListener("click", () => {
      area.classList.add("hidden");
      area.replaceChildren();
    });
    confirm.addEventListener("click", async () => {
      confirm.disabled = true;
      const result = await Bibliomia.api("v1/loans/" + encodeURIComponent(loan.id) + "/return", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: "{}",
      });
      if (!result.ok) {
        confirm.disabled = false;
        showActiveLoansMessage(result.error, true);
        return;
      }
      await loadActiveLoans({ preserveStatus: true });
      showActiveLoansMessage("Returned \"" + title + "\". Reshelve at " + locationName + ".", false);
      await Bibliomia.loadSummary(document.getElementById("summary"));
      await loadBrowse();
    });
  }

  function renderActiveLoans(loans) {
    if (!activeLoansList) return;
    const sorted = sortActiveLoans(loans || []);
    activeLoansList.replaceChildren();
    const overdueCount = sorted.filter((loan) => !!loan.is_overdue).length;
    if (activeLoansSummary) {
      activeLoansSummary.replaceChildren();
      const totalSpan = document.createElement("span");
      totalSpan.textContent = sorted.length + (sorted.length === 1 ? " active loan" : " active loans");
      activeLoansSummary.appendChild(totalSpan);
      if (overdueCount) {
        activeLoansSummary.appendChild(document.createTextNode(" · "));
        const overdueSpan = document.createElement("span");
        overdueSpan.className = "overdue";
        overdueSpan.textContent = overdueCount + " overdue";
        activeLoansSummary.appendChild(overdueSpan);
      }
    }
    if (!sorted.length) {
      const empty = document.createElement("p");
      empty.className = "state-message";
      empty.textContent = "No active loans.";
      activeLoansList.appendChild(empty);
      return;
    }
    for (const loan of sorted) {
      const copy = loan.copy || {};
      const book = copy.book || {};
      const borrowerName = (loan.borrower && loan.borrower.display_name) || "Unknown borrower";
      const title = book.title || "Unknown book";
      const authors = (book.authors || []).filter(Boolean).join(", ");
      const locationName = (copy.location && copy.location.name) || "No location";
      const inventory = copy.inventory_code ? " · " + copy.inventory_code : "";

      const row = document.createElement("div");
      row.className = "active-loan-row" + (loan.is_overdue ? " overdue" : "");

      const main = document.createElement("div");
      main.className = "loan-main";
      const titleEl = document.createElement("p");
      titleEl.className = "active-loan-title";
      titleEl.textContent = title;
      main.appendChild(titleEl);
      if (authors) {
        const authorsEl = document.createElement("p");
        authorsEl.className = "active-loan-authors";
        authorsEl.textContent = authors;
        main.appendChild(authorsEl);
      }
      const borrowerEl = document.createElement("p");
      borrowerEl.className = "active-loan-meta";
      const borrowerStrong = document.createElement("strong");
      borrowerStrong.textContent = borrowerName;
      borrowerEl.append("Borrowed by ", borrowerStrong, " · " + locationName + inventory);
      main.appendChild(borrowerEl);
      const datesEl = document.createElement("p");
      datesEl.className = "active-loan-meta";
      const dueText = loan.due_at ? "Due " + formatLoanDate(loan.due_at) : "No due date";
      datesEl.append("Checked out " + (formatLoanDate(loan.checked_out_at) || "unknown") + " · ");
      const dueStrong = document.createElement("strong");
      dueStrong.className = loan.is_overdue ? "loan-due loan-due-overdue" : "loan-due";
      dueStrong.textContent = dueText;
      datesEl.appendChild(dueStrong);
      main.appendChild(datesEl);
      row.appendChild(main);

      const side = document.createElement("div");
      side.className = "loan-side";
      const actions = document.createElement("div");
      actions.className = "active-loan-actions";
      if (loan.is_overdue) {
        const badge = document.createElement("span");
        badge.className = "overdue-badge";
        badge.textContent = "Overdue";
        actions.appendChild(badge);
      }
      const returnBtn = document.createElement("button");
      returnBtn.type = "button";
      returnBtn.className = "secondary loan-return";
      returnBtn.textContent = "Return";
      actions.appendChild(returnBtn);
      side.appendChild(actions);
      row.appendChild(side);

      const actionArea = document.createElement("div");
      actionArea.className = "active-loan-action-area hidden";
      returnBtn.addEventListener("click", () => {
        showLoanReturnConfirm(actionArea, loan, title, borrowerName, locationName);
      });
      row.appendChild(actionArea);
      activeLoansList.appendChild(row);
    }
  }

  async function loadActiveLoans(options) {
    options = options || {};
    if (!activeLoansList) return;
    if (!options.preserveStatus) hideActiveLoansMessage();
    if (activeLoansSummary) activeLoansSummary.textContent = "";
    activeLoansList.replaceChildren();
    const loading = document.createElement("p");
    loading.className = "state-message";
    loading.textContent = "Loading active loans...";
    activeLoansList.appendChild(loading);
    const result = await Bibliomia.api("v1/loans/active");
    if (!result.ok) {
      activeLoansList.replaceChildren();
      showActiveLoansMessage(result.error, true);
      const retry = document.createElement("button");
      retry.type = "button";
      retry.className = "secondary";
      retry.textContent = "Try again";
      retry.addEventListener("click", () => loadActiveLoans());
      activeLoansList.appendChild(retry);
      return;
    }
    renderActiveLoans(result.data || []);
  }

  activeLoansOpen?.addEventListener("click", async () => {
    headerMenu?.classList.add("hidden");
    menuButton?.setAttribute("aria-expanded", "false");
    Bibliomia.openSheet("active-loans-sheet", menuButton);
    await loadActiveLoans();
  });

  function hideOwnerSettingsMessage() {
    if (ownerSettingsStatus) ownerSettingsStatus.classList.add("hidden");
  }

  function showOwnerSettingsMessage(message, isError) {
    if (!ownerSettingsStatus) return;
    ownerSettingsStatus.textContent = message;
    ownerSettingsStatus.className = "banner" + (isError ? " error" : "");
    ownerSettingsStatus.classList.remove("hidden");
  }

  function selectedOwnerPersonIds() {
    if (!ownerSettingsList) return [];
    return [...ownerSettingsList.querySelectorAll('input[type="checkbox"]:checked')].map((cb) => cb.value);
  }

  function renderOwnerSettings(data) {
    if (!ownerSettingsList) return;
    ownerSettingsList.replaceChildren();
    const persons = (data && data.persons) || [];
    const fallback = (data && data.fallback_members) || [];
    const fallbackNote = fallback.length
      ? " Fallback names from configuration: " + fallback.join(", ") + "."
      : "";
    if (ownerSettingsSave) ownerSettingsSave.disabled = persons.length === 0;
    if (ownerSettingsReset) ownerSettingsReset.disabled = !(data && data.has_saved_selection);
    if (ownerSettingsNote) {
      if (!persons.length) {
        ownerSettingsNote.textContent = fallback.length
          ? "No Home Assistant person accounts were discovered." + fallbackNote
          : "No Home Assistant person accounts were discovered. Add people in Home Assistant or configure fallback names in the add-on options.";
      } else if (data && data.has_saved_selection) {
        ownerSettingsNote.textContent = "Custom selection saved." + fallbackNote;
      } else {
        const source = data && data.selection_source === "config"
          ? "configured owner_persons filter"
          : "all discovered Home Assistant persons";
        ownerSettingsNote.textContent = "Using default: " + source + "." + fallbackNote;
      }
    }
    if (!persons.length) {
      const empty = document.createElement("p");
      empty.className = "state-message";
      empty.textContent = "No Home Assistant persons discovered.";
      ownerSettingsList.appendChild(empty);
      return;
    }
    for (const person of persons) {
      const label = document.createElement("label");
      label.className = "owner-person-option";
      const checkbox = document.createElement("input");
      checkbox.type = "checkbox";
      checkbox.value = person.entity_id;
      checkbox.checked = !!person.selected;
      label.appendChild(checkbox);
      const text = document.createElement("span");
      text.className = "owner-person-text";
      const name = document.createElement("span");
      name.className = "owner-person-name";
      name.textContent = person.name || person.entity_id;
      text.appendChild(name);
      const entity = document.createElement("span");
      entity.className = "owner-person-entity";
      entity.textContent = person.entity_id;
      text.appendChild(entity);
      label.appendChild(text);
      ownerSettingsList.appendChild(label);
    }
  }

  async function loadOwnerSettings() {
    if (!ownerSettingsList) return;
    hideOwnerSettingsMessage();
    ownerSettingsList.replaceChildren();
    if (ownerSettingsNote) ownerSettingsNote.textContent = "";
    if (ownerSettingsSave) ownerSettingsSave.disabled = true;
    if (ownerSettingsReset) ownerSettingsReset.disabled = true;
    const loading = document.createElement("p");
    loading.className = "state-message";
    loading.textContent = "Loading owner settings...";
    ownerSettingsList.appendChild(loading);
    const result = await Bibliomia.api("v1/owner-settings");
    if (!result.ok) {
      ownerSettingsList.replaceChildren();
      showOwnerSettingsMessage(result.error, true);
      const retry = document.createElement("button");
      retry.type = "button";
      retry.className = "secondary";
      retry.textContent = "Try again";
      retry.addEventListener("click", () => loadOwnerSettings());
      ownerSettingsList.appendChild(retry);
      return;
    }
    renderOwnerSettings(result.data || {});
  }

  async function refreshOwnersAfterSettingsChange() {
    const fresh = await Bibliomia.loadAccess();
    if (fresh && Array.isArray(fresh.household_members)) {
      access.household_members = fresh.household_members;
      access.default_owner_name = fresh.default_owner_name || "";
    }
    if (!ownerFilter) return;
    const previous = ownerFilter.value;
    while (ownerFilter.options.length > 1) ownerFilter.remove(1);
    loadOwners();
    if (previous && Array.from(ownerFilter.options).some((o) => o.value === previous)) {
      ownerFilter.value = previous;
    } else if (previous) {
      ownerFilter.value = "";
      loadBooks();
    }
  }

  ownerSettingsOpen?.addEventListener("click", async () => {
    headerMenu?.classList.add("hidden");
    menuButton?.setAttribute("aria-expanded", "false");
    Bibliomia.openSheet("owner-settings-sheet", menuButton);
    await loadOwnerSettings();
  });
  ownerSettingsSelectAll?.addEventListener("click", () => {
    ownerSettingsList?.querySelectorAll('input[type="checkbox"]').forEach((cb) => { cb.checked = true; });
  });
  ownerSettingsClear?.addEventListener("click", () => {
    ownerSettingsList?.querySelectorAll('input[type="checkbox"]').forEach((cb) => { cb.checked = false; });
  });
  ownerSettingsSave?.addEventListener("click", async () => {
    if (ownerSettingsSave) ownerSettingsSave.disabled = true;
    const result = await Bibliomia.api("v1/owner-settings", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ entity_ids: selectedOwnerPersonIds() }),
    });
    if (ownerSettingsSave) ownerSettingsSave.disabled = false;
    if (!result.ok) {
      showOwnerSettingsMessage(result.error, true);
      return;
    }
    renderOwnerSettings(result.data || {});
    showOwnerSettingsMessage("Owner options saved.", false);
    await refreshOwnersAfterSettingsChange();
  });
  ownerSettingsReset?.addEventListener("click", async () => {
    if (ownerSettingsReset) ownerSettingsReset.disabled = true;
    const result = await Bibliomia.api("v1/owner-settings", { method: "DELETE" });
    if (!result.ok) {
      if (ownerSettingsReset) ownerSettingsReset.disabled = false;
      showOwnerSettingsMessage(result.error, true);
      return;
    }
    renderOwnerSettings(result.data || {});
    showOwnerSettingsMessage("Reset to configuration defaults.", false);
    await refreshOwnersAfterSettingsChange();
  });

  menuButton?.addEventListener("click", () => {
    const open = headerMenu.classList.toggle("hidden");
    menuButton.setAttribute("aria-expanded", open ? "false" : "true");
  });
  document.addEventListener("click", (e) => {
    if (headerMenu && !headerMenu.contains(e.target) && !menuButton?.contains(e.target)) {
      headerMenu.classList.add("hidden");
      menuButton?.setAttribute("aria-expanded", "false");
    }
  });

  filtersToggle?.addEventListener("click", () => {
    const open = filtersPanel?.classList.toggle("open");
    filtersToggle.setAttribute("aria-expanded", open ? "true" : "false");
  });

  function clearScanStatus() {
    if (scanStatus) scanStatus.classList.add("hidden");
  }

  function showScanError(message) {
    if (!scanStatus) return;
    scanStatus.textContent = message;
    scanStatus.className = "banner error";
    scanStatus.classList.remove("hidden");
  }

  scanOpenButton?.addEventListener("click", () => {
    Bibliomia.hideStatus();
    resetScan?.();
    clearScanStatus();
    scanResult.classList.add("hidden");
    scanResult.replaceChildren();
    manualInput.value = "";
    Bibliomia.openSheet("scan-sheet", scanOpenButton);
  });

  const { stop: stopScan, reset: resetScan } = Bibliomia.setupScanner((text, meta) => {
    processScan(text, meta);
  }, { statusId: "scan-status" });

  manualForm?.addEventListener("submit", (e) => {
    e.preventDefault();
    const value = (manualInput?.value || "").trim();
    if (!value) return;
    processScan(value);
  });

  let searchTimer = null;
  searchForm?.addEventListener("submit", (e) => {
    e.preventDefault();
    clearTimeout(searchTimer);
    syncUrlState("push");
    loadBrowse();
  });
  searchInput?.addEventListener("input", () => {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(() => {
      syncUrlState("push");
      loadBrowse();
    }, 250);
  });
  [locationFilter, availabilityFilter, ownerFilter, genreFilter, sortBy].filter(Boolean).forEach((el) => el.addEventListener("change", () => {
    syncUrlState("push");
    loadBooks();
  }));
  clearFilters?.addEventListener("click", () => {
    resetFilters();
    syncUrlState("push");
    loadBooks();
  });

  document.addEventListener("keydown", (e) => {
    if (e.defaultPrevented) return;
    const target = e.target;
    const typing = target && (target.tagName === "INPUT" || target.tagName === "TEXTAREA" || target.tagName === "SELECT" || target.isContentEditable);
    if (e.key === "/" && !typing && !e.metaKey && !e.ctrlKey && !e.altKey) {
      if (document.querySelector(".sheet:not(.hidden)")) return;
      if (searchInput) {
        e.preventDefault();
        searchInput.focus();
        searchInput.select();
      }
      return;
    }
    if (e.key === "Escape") {
      if (headerMenu && !headerMenu.classList.contains("hidden")) {
        headerMenu.classList.add("hidden");
        menuButton?.setAttribute("aria-expanded", "false");
        menuButton?.focus({ preventScroll: true });
        return;
      }
      if (document.querySelector(".sheet:not(.hidden)")) return;
      if ((target === searchInput || !typing) && searchInput && searchInput.value) {
        e.preventDefault();
        searchInput.value = "";
        renderActiveFilters();
        syncUrlState("push");
        loadBrowse();
      }
    }
  });

  window.addEventListener("popstate", () => {
    const state = readStateFromUrl();
    applyStateToControls(state);
    applyBrowseMode();
    renderActiveFilters();
    loadBrowse();
  });

  async function loadLocations() {
    const result = await Bibliomia.api("v1/locations");
    if (!result.ok) return;
    locationsCache = result.data || [];
    if (!locationFilter) return;
    for (const loc of locationsCache) {
      const opt = document.createElement("option");
      opt.value = String(loc.id);
      opt.textContent = loc.name;
      locationFilter.appendChild(opt);
    }
  }

  async function loadGenres() {
    if (!genreFilter) return;
    const previous = genreFilter.value;
    const result = await Bibliomia.api("v1/genres");
    if (!result.ok) return;
    [...genreFilter.querySelectorAll("option")].slice(1).forEach((o) => o.remove());
    for (const genre of (result.data || [])) {
      const opt = document.createElement("option");
      opt.value = genre;
      opt.textContent = genre;
      genreFilter.appendChild(opt);
    }
    if (previous && Array.from(genreFilter.options).some((o) => o.value === previous)) {
      genreFilter.value = previous;
    } else if (previous) {
      genreFilter.value = "";
      loadBooks();
    }
  }

  function loadOwners() {
    if (!ownerFilter) return;
    const members = Bibliomia.ownerOptions(access);
    for (const name of members) {
      const opt = document.createElement("option");
      opt.value = name;
      opt.textContent = name;
      ownerFilter.appendChild(opt);
    }
  }

  async function loadBooks() {
    if (!booksList) return;
    if (currentBrowse !== "library") return;
    renderActiveFilters();
    if (!booksList.querySelector(".book-card")) renderLoadingState("Loading books...");
    const params = new URLSearchParams();
    const q = (searchInput?.value || "").trim();
    if (q) params.set("q", q);
    if (locationFilter?.value) params.set("location_id", locationFilter.value);
    if (ownerFilter?.value) params.set("owner", ownerFilter.value);
    if (activeAuthor) params.set("author", activeAuthor);
    if (genreFilter?.value) params.set("genre", genreFilter.value);
    if (activeSeries) params.set("series", activeSeries);
    if (sortBy?.value) params.set("sort", sortBy.value);
    if (availabilityFilter?.value === "available") params.set("available", "true");
    if (availabilityFilter?.value === "checked_out") params.set("available", "false");
    const qs = params.toString();
    const result = await Bibliomia.api("v1/books" + (qs ? "?" + qs : ""));
    if (!result.ok) {
      Bibliomia.showError(result.error);
      return;
    }
    renderBooks(result.data || []);
  }

  function bookListHeader() {
    const header = document.createElement("div");
    header.className = "book-list-header";
    header.setAttribute("aria-hidden", "true");
    for (const label of ["Cover", "Title", "Author", "Series", "Year", "Availability"]) {
      const span = document.createElement("span");
      span.textContent = label;
      header.appendChild(span);
    }
    return header;
  }

  function renderBooks(books) {
    booksList.replaceChildren();
    if (resultCount) {
      resultCount.textContent = books.length + (books.length === 1 ? " book" : " books");
    }
    if (!books.length) {
      renderEmptyState(
        "No books found. Try a different search or filter.",
        access.can_add_copy ? { href: "add", label: "Add a book" } : null
      );
      return;
    }
    booksList.appendChild(bookListHeader());
    for (const book of books) {
      booksList.appendChild(bookCard(book));
    }
  }

  function bookCoverPlaceholder(book) {
    const placeholder = document.createElement("div");
    placeholder.className = "book-cover book-cover-placeholder";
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

  function bookAvailability(book) {
    if (book.reference_only) return { label: "Reference only", kind: "reference" };
    const total = Number(book.total_copies || 0);
    const available = Number(book.available_copies || 0);
    const checkedOut = Number(book.checked_out_copies || 0);
    if (available > 0) {
      return { label: available === 1 ? "Available" : available + " available", kind: "available" };
    }
    if (checkedOut > 0) return { label: "Checked out", kind: "checked-out" };
    if (total === 0) return { label: "No copies", kind: "unavailable" };
    return { label: "Unavailable", kind: "unavailable" };
  }

  function bookCard(book) {
    const card = document.createElement("button");
    card.type = "button";
    card.className = "book-card";
    if (book.cover_url) {
      const img = document.createElement("img");
      img.className = "book-cover";
      img.alt = "";
      img.loading = "lazy";
      img.src = book.cover_url;
      img.addEventListener("error", () => {
        img.replaceWith(bookCoverPlaceholder(book));
      });
      card.appendChild(img);
    } else {
      card.appendChild(bookCoverPlaceholder(book));
    }

    const body = document.createElement("div");
    body.className = "book-card-body";
    if (book.series_name) {
      const series = document.createElement("p");
      series.className = "book-card-series";
      series.textContent = book.series_name + (book.series_position ? " #" + book.series_position : "");
      body.appendChild(series);
    }
    const title = document.createElement("p");
    title.className = "book-card-title";
    title.textContent = book.title;
    body.appendChild(title);
    const authorsText = (book.authors || []).join(", ");
    const authors = document.createElement("p");
    authors.className = "book-card-authors";
    authors.textContent = authorsText;
    body.appendChild(authors);
    const year = document.createElement("p");
    year.className = "book-card-year";
    year.textContent = bookYear(book.published_date);
    body.appendChild(year);
    const availabilityInfo = bookAvailability(book);
    const availability = document.createElement("span");
    availability.className = "book-card-availability status-" + availabilityInfo.kind;
    const dot = document.createElement("span");
    dot.className = "book-status-dot";
    dot.setAttribute("aria-hidden", "true");
    const availabilityText = document.createElement("span");
    availabilityText.textContent = availabilityInfo.label;
    availability.appendChild(dot);
    availability.appendChild(availabilityText);
    body.appendChild(availability);
    if (book.description) {
      const description = document.createElement("p");
      description.className = "book-card-description";
      description.textContent = book.description;
      body.appendChild(description);
    }
    card.appendChild(body);
    card.addEventListener("click", (event) => openBookDetail(book.id, { trigger: event.currentTarget }));
    return card;
  }

  function bookYear(publishedDate) {
    const match = String(publishedDate || "").match(/\b(\d{4})\b/);
    return match ? match[1] : "";
  }

  function loadBrowse() {
    if (currentBrowse === "authors") return loadAuthorsBrowse();
    if (currentBrowse === "genres") return loadGenresBrowse();
    return loadBooks();
  }

  function setResultCount(count, noun) {
    if (!resultCount) return;
    resultCount.textContent = count + " " + (count === 1 ? noun : noun + "s");
  }

  function renderStateMessage(message, action) {
    booksList.replaceChildren();
    const wrap = document.createElement("div");
    wrap.className = "state-message";
    const p = document.createElement("p");
    p.textContent = message;
    wrap.appendChild(p);
    if (action && action.href && action.label) {
      const link = document.createElement("a");
      link.className = "button-link";
      link.href = action.href;
      link.textContent = action.label;
      wrap.appendChild(link);
    }
    booksList.appendChild(wrap);
  }

  function renderLoadingState(message) {
    renderStateMessage(message || "Loading...");
  }

  function renderEmptyState(message, action) {
    renderStateMessage(message, action);
  }

  function entityCard(name, count, noun, onClick) {
    const card = document.createElement("button");
    card.type = "button";
    card.className = "book-card entity-card";
    const body = document.createElement("div");
    body.className = "book-card-body";
    const title = document.createElement("p");
    title.className = "book-card-title";
    title.textContent = name;
    body.appendChild(title);
    const meta = document.createElement("p");
    meta.className = "book-card-authors";
    meta.textContent = count + " " + (count === 1 ? noun : noun + "s");
    body.appendChild(meta);
    card.appendChild(body);
    card.addEventListener("click", onClick);
    return card;
  }

  function matchesText(haystack, needle) {
    const normalized = String(haystack || "")
      .normalize("NFKD")
      .replace(/[\u0300-\u036f]/g, "")
      .toLowerCase();
    const query = String(needle || "")
      .normalize("NFKD")
      .replace(/[\u0300-\u036f]/g, "")
      .trim()
      .toLowerCase();
    return !query || normalized.includes(query);
  }

  async function loadAuthorsBrowse() {
    if (booksList) renderLoadingState("Loading authors...");
    const result = await Bibliomia.api("v1/authors");
    if (!result.ok) { Bibliomia.showError(result.error); return; }
    authorsCache = result.data || [];
    renderAuthorsBrowse();
  }

  function renderAuthorsBrowse() {
    if (!booksList) return;
    if (currentBrowse !== "authors") return;
    const query = (searchInput?.value || "").trim();
    const authors = authorsCache.filter((item) => matchesText(item.name, query));
    booksList.replaceChildren();
    setResultCount(authors.length, "author");
    if (!authors.length) {
      renderEmptyState(query ? "No authors match your search." : "No authors in the library yet.");
      return;
    }
    for (const author of authors) {
      booksList.appendChild(
        entityCard(author.name, author.count, "book", () => switchToLibrary({ author: author.name }))
      );
    }
  }

  async function loadGenresBrowse() {
    if (booksList) renderLoadingState("Loading genres...");
    const result = await Bibliomia.api("v1/genres/summary");
    if (!result.ok) { Bibliomia.showError(result.error); return; }
    genresBrowseCache = result.data || [];
    renderGenresBrowse();
  }

  function renderGenresBrowse() {
    if (!booksList) return;
    if (currentBrowse !== "genres") return;
    const query = (searchInput?.value || "").trim();
    const genres = genresBrowseCache.filter((item) => matchesText(item.name, query));
    booksList.replaceChildren();
    setResultCount(genres.length, "genre");
    if (!genres.length) {
      renderEmptyState(query ? "No genres match your search." : "No genres in the library yet.");
      return;
    }
    for (const genre of genres) {
      booksList.appendChild(
        entityCard(genre.name, genre.count, "book", () => switchToLibrary({ genre: genre.name }))
      );
    }
  }

  function switchToLibrary(options) {
    currentBrowse = "library";
    if (searchInput) searchInput.value = "";
    applyBrowseMode();
    filterBy(options || {});
  }

  function renderActiveFilters() {
    const container = document.getElementById("active-filters");
    if (!container) return;
    container.replaceChildren();
    if (currentBrowse !== "library") {
      container.classList.add("hidden");
      if (filterCountEl) { filterCountEl.textContent = ""; filterCountEl.classList.add("hidden"); }
      return;
    }
    const chips = [];
    const addChip = (label, clear) => chips.push({ label: label, clear: clear });

    const q = (searchInput?.value || "").trim();
    if (q) addChip('Search: "' + q + '"', () => { if (searchInput) searchInput.value = ""; });

    if (locationFilter?.value) {
      const locationName = (locationsCache.find((loc) => String(loc.id) === locationFilter.value) || {}).name
        || locationFilter.selectedOptions[0]?.textContent
        || locationFilter.value;
      addChip("Location: " + locationName, () => { locationFilter.value = ""; });
    }
    if (availabilityFilter?.value) {
      addChip(
        "Availability: " + (availabilityFilter.selectedOptions[0]?.textContent || availabilityFilter.value),
        () => { availabilityFilter.value = ""; }
      );
    }
    if (ownerFilter?.value) addChip("Owner: " + ownerFilter.value, () => { ownerFilter.value = ""; });
    if (activeAuthor) addChip("Author: " + activeAuthor, () => { activeAuthor = ""; });
    if (genreFilter?.value) addChip("Genre: " + genreFilter.value, () => { genreFilter.value = ""; });
    if (activeSeries) addChip("Series: " + activeSeries, () => { activeSeries = ""; });

    if (filterCountEl) {
      filterCountEl.textContent = chips.length ? String(chips.length) : "";
      filterCountEl.classList.toggle("hidden", !chips.length);
    }
    if (!chips.length) {
      container.classList.add("hidden");
      return;
    }
    container.classList.remove("hidden");
    for (const item of chips) {
      const chip = document.createElement("span");
      chip.className = "filter-chip";
      chip.appendChild(document.createTextNode(item.label));
      const clear = document.createElement("button");
      clear.type = "button";
      clear.setAttribute("aria-label", "Clear " + item.label);
      clear.innerHTML = '<svg class="icon" aria-hidden="true" focusable="false"><use href="static/icons.svg#icon-close"></use></svg>';
      clear.addEventListener("click", () => {
        item.clear();
        renderActiveFilters();
        syncUrlState("push");
        loadBooks();
      });
      chip.appendChild(clear);
      container.appendChild(chip);
    }
  }

  function ensureSelectOption(el, value) {
    if (!el || value == null) return;
    const wanted = String(value);
    if (!Array.from(el.options).some((o) => o.value.toLowerCase() === wanted.toLowerCase())) {
      const opt = document.createElement("option");
      opt.value = wanted;
      opt.textContent = wanted;
      el.appendChild(opt);
    }
    const match = Array.from(el.options).find((o) => o.value.toLowerCase() === wanted.toLowerCase());
    if (match) el.value = match.value;
  }

  function filterFromDetail(options) {
    Bibliomia.closeSheet("book-sheet");
    filterBy(options);
  }

  function filterBy(options) {
    options = options || {};
    // Author/series links are meant to show everything for that author/series,
    // so clear any other active filters first.
    if (options.search != null || options.series != null || options.author != null) {
      if (searchInput) searchInput.value = "";
      for (const id of ["filter-location", "filter-availability", "filter-owner", "filter-genre"]) {
        const el = document.getElementById(id);
        if (el) el.value = "";
      }
      activeSeries = "";
      activeAuthor = "";
    }
    if (options.series != null || options.author != null) {
      const url = new URL(window.location.href);
      if (url.searchParams.has("book")) {
        url.searchParams.delete("book");
        window.history.replaceState(null, "", url.pathname + url.search + url.hash);
      }
    }
    if (searchInput && options.search != null) searchInput.value = options.search;
    if (options.series != null) activeSeries = String(options.series);
    if (options.author != null) activeAuthor = String(options.author);
    let usedDropdownFilter = false;
    for (const [id, value] of [
      ["filter-location", options.location],
      ["filter-availability", options.availability],
      ["filter-owner", options.owner],
      ["filter-genre", options.genre],
    ]) {
      const el = document.getElementById(id);
      if (el && value != null) {
        if (id === "filter-genre") ensureSelectOption(el, value);
        else el.value = value;
        usedDropdownFilter = true;
      }
    }
    // The filters live in a collapsed <details>; open it so the active filter is visible.
    if (usedDropdownFilter) {
      filtersPanel?.classList.add("open");
      filtersToggle?.setAttribute("aria-expanded", "true");
    }
    renderActiveFilters();
    syncUrlState("push");
    loadBooks();
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  async function openBookDetail(bookId, options) {
    options = options || {};
    bookDetail.replaceChildren();
    bookSheetTitle.textContent = "Book";
    Bibliomia.openSheet("book-sheet", options.trigger);

    const [bookRes, copiesRes] = await Promise.all([
      Bibliomia.api("v1/books/" + bookId),
      Bibliomia.api("v1/copies?book_id=" + bookId),
    ]);
    if (!bookRes.ok) { Bibliomia.showError(bookRes.error); return; }
    const book = bookRes.data;
    const copies = copiesRes.ok ? (copiesRes.data || []) : [];
    const activeLoansByCopy = new Map();
    if (copies.some((copy) => copy.status === "checked_out")) {
      const loansRes = await Bibliomia.api("v1/loans/active");
      if (loansRes.ok) {
        for (const loan of loansRes.data || []) activeLoansByCopy.set(loan.copy_id, loan);
      }
    }
    bookSheetTitle.textContent = book.title;

    // hero
    const top = document.createElement("div");
    top.className = "book-detail-top";

    if (book.cover_url) {
      const img = document.createElement("img");
      img.className = "book-cover detail-cover";
      img.alt = "Book cover";
      img.src = book.cover_url;
      img.addEventListener("error", () => {
        const placeholder = bookCoverPlaceholder(book);
        placeholder.classList.add("detail-cover");
        img.replaceWith(placeholder);
      });
      top.appendChild(img);
    } else {
      const placeholder = bookCoverPlaceholder(book);
      placeholder.classList.add("detail-cover");
      top.appendChild(placeholder);
    }

    const meta = document.createElement("div");
    meta.className = "book-detail-meta";
    if (book.series_name) {
      const series = document.createElement("p");
      series.className = "detail-series";
      const link = document.createElement("button");
      link.type = "button";
      link.className = "inline-link";
      link.textContent = book.series_name + (book.series_position ? " #" + book.series_position : "");
      link.addEventListener("click", () => {
        filterFromDetail({ series: book.series_name });
      });
      series.appendChild(link);
      meta.appendChild(series);
    }
    const title = document.createElement("h3");
    title.className = "detail-title";
    title.textContent = book.title;
    meta.appendChild(title);
    if (book.subtitle) {
      const p = document.createElement("p");
      p.className = "meta detail-subtitle";
      p.textContent = book.subtitle;
      meta.appendChild(p);
    }
    if (book.authors && book.authors.length) {
      const p = document.createElement("p");
      p.className = "detail-authors";
      book.authors.forEach((author, index) => {
        if (index) p.appendChild(document.createTextNode(", "));
        const link = document.createElement("button");
        link.type = "button";
        link.className = "inline-link";
        link.textContent = author;
        link.addEventListener("click", () => filterFromDetail({ author: author }));
        p.appendChild(link);
      });
      meta.appendChild(p);
    }

    const metaGrid = document.createElement("div");
    metaGrid.className = "meta-grid";
    addMetaField(metaGrid, "Publisher", book.publisher);
    addMetaField(metaGrid, "Published", book.published_date);
    addMetaField(metaGrid, "Genres", (book.genres || []).join(", "));
    if (book.reference_only) addMetaField(metaGrid, "Reference only", "Yes");
    const isbn = (book.identifiers || []).find((i) => i.scheme === "isbn_13") || (book.identifiers || [])[0];
    if (isbn) addMetaField(metaGrid, "ISBN", isbn.normalized_value || isbn.value);
    if (metaGrid.children.length) meta.appendChild(metaGrid);

    if (book.description) {
      const description = document.createElement("p");
      description.className = "description";
      description.textContent = book.description;
      meta.appendChild(description);
    }
    top.appendChild(meta);
    bookDetail.appendChild(top);

    const metadataEditor = document.createElement("div");
    metadataEditor.className = "metadata-editor";
    if (access.role === "admin") {
      const adminActions = document.createElement("div");
      adminActions.className = "detail-actions";
      const editBtn = document.createElement("button");
      editBtn.type = "button";
      editBtn.className = "secondary";
      editBtn.textContent = "Edit details";
      editBtn.addEventListener("click", () => renderEditBookForm(metadataEditor, book, book.id));
      const refreshBtn = document.createElement("button");
      refreshBtn.type = "button";
      refreshBtn.className = "secondary";
      refreshBtn.textContent = "Refresh metadata";
      refreshBtn.addEventListener("click", () => renderRefreshMetadata(metadataEditor, book, book.id));
      adminActions.appendChild(editBtn);
      adminActions.appendChild(refreshBtn);
      bookDetail.appendChild(adminActions);
    }
    bookDetail.appendChild(metadataEditor);

    // copies
    const h = document.createElement("h3");
    h.className = "section-title";
    h.appendChild(document.createTextNode("Copies"));
    const copyCount = document.createElement("span");
    copyCount.className = "copy-count";
    copyCount.textContent = String(copies.length);
    h.appendChild(copyCount);
    bookDetail.appendChild(h);

    if (!copies.length) {
      const p = document.createElement("p");
      p.className = "meta";
      p.textContent = "No copies in the library yet.";
      bookDetail.appendChild(p);
    }

    for (const copy of copies) {
      bookDetail.appendChild(copyRow(copy, book, options, activeLoansByCopy.get(copy.id) || null));
    }
  }

  function renderEditBookForm(container, book, bookId) {
    container.replaceChildren();
    const form = document.createElement("div");
    form.className = "checkout-form";

    const heading = document.createElement("p");
    heading.className = "field";
    const strong = document.createElement("strong");
    strong.textContent = "Edit book details";
    heading.appendChild(strong);
    form.appendChild(heading);

    const addInput = (labelText, value, multiline) => {
      const label = document.createElement("label");
      label.className = "form-label";
      label.textContent = labelText;
      const input = multiline ? document.createElement("textarea") : document.createElement("input");
      if (multiline) input.rows = 3;
      else input.type = "text";
      input.value = value || "";
      form.appendChild(label);
      form.appendChild(input);
      return input;
    };

    const titleInput = addInput("Title", book.title);
    const subtitleInput = addInput("Subtitle", book.subtitle);
    const authorsInput = addInput("Authors (comma-separated)", (book.authors || []).join(", "));
    const genresInput = addInput("Genres (comma-separated)", (book.genres || []).join(", "));
    const genreSuggestions = document.createElement("datalist");
    genreSuggestions.id = "edit-genre-suggestions";
    genresInput.setAttribute("list", genreSuggestions.id);
    form.appendChild(genreSuggestions);
    Bibliomia.api("v1/genres?include_canonical=true").then((result) => {
      if (!result.ok) return;
      for (const genre of (result.data || [])) {
        const opt = document.createElement("option");
        opt.value = genre;
        genreSuggestions.appendChild(opt);
      }
    });
    const publisherInput = addInput("Publisher", book.publisher);
    const publishedInput = addInput("Published year", book.published_date);
    const seriesInput = addInput("Series", book.series_name);
    const seriesPositionInput = addInput("Series position", book.series_position);
    const coverInput = addInput("Cover URL", book.cover_url);
    const descriptionInput = addInput("Description", book.description, true);
    const referenceRow = document.createElement("div");
    referenceRow.className = "checkbox-field";
    const referenceInput = document.createElement("input");
    referenceInput.type = "checkbox";
    referenceInput.id = "edit-book-reference-only";
    referenceInput.checked = !!book.reference_only;
    const referenceLabel = document.createElement("label");
    referenceLabel.htmlFor = referenceInput.id;
    referenceLabel.textContent = "Reference only (never allow checkout)";
    referenceRow.appendChild(referenceInput);
    referenceRow.appendChild(referenceLabel);
    form.appendChild(referenceRow);

    const buttons = document.createElement("div");
    buttons.className = "row";
    buttons.style.marginTop = "0.75rem";
    const save = document.createElement("button");
    save.type = "button";
    save.textContent = "Save details";
    const cancel = document.createElement("button");
    cancel.type = "button";
    cancel.className = "secondary";
    cancel.textContent = "Cancel";
    buttons.appendChild(save);
    buttons.appendChild(cancel);
    form.appendChild(buttons);
    container.appendChild(form);

    const splitList = (value) => value.split(",").map((v) => v.trim()).filter(Boolean);
    cancel.addEventListener("click", () => container.replaceChildren());
    save.addEventListener("click", async () => {
      if (!titleInput.value.trim()) { Bibliomia.showError("Title is required."); return; }
      const result = await Bibliomia.api("v1/books/" + encodeURIComponent(bookId), {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          title: titleInput.value.trim(),
          subtitle: subtitleInput.value.trim() || null,
          authors: splitList(authorsInput.value),
          genres: splitList(genresInput.value),
          reference_only: !!referenceInput.checked,
          publisher: publisherInput.value.trim() || null,
          published_date: publishedInput.value.trim() || null,
          series_name: seriesInput.value.trim() || null,
          series_position: seriesPositionInput.value.trim() || null,
          cover_url: coverInput.value.trim() || null,
          description: descriptionInput.value.trim() || null,
        }),
      });
      if (!result.ok) { Bibliomia.showError(result.error); return; }
      Bibliomia.showStatus("Book details updated.");
      await openBookDetail(bookId);
      await loadBooks();
      await loadGenres();
    });
  }

  async function renderRefreshMetadata(container, book, bookId) {
    container.replaceChildren();
    const loading = document.createElement("p");
    loading.className = "meta";
    loading.textContent = "Looking up metadata...";
    container.appendChild(loading);
    const result = await Bibliomia.api("v1/books/" + encodeURIComponent(bookId) + "/refresh-metadata", { method: "POST" });
    if (!result.ok) {
      container.replaceChildren();
      const error = document.createElement("p");
      error.className = "meta";
      error.textContent = result.error;
      container.appendChild(error);
      return;
    }
    container.replaceChildren();
    const data = result.data || {};
    if (!data.proposed_book) {
      const none = document.createElement("p");
      none.className = "meta";
      none.textContent = (data.warnings || ["No metadata found."]).join(" ");
      container.appendChild(none);
      return;
    }
    const proposed = data.proposed_book;
    const box = document.createElement("div");
    box.className = "checkout-form";
    const heading = document.createElement("p");
    heading.className = "field";
    const strong = document.createElement("strong");
    strong.textContent = "Proposed metadata from " + (data.source || "provider");
    heading.appendChild(strong);
    box.appendChild(heading);

    const list = document.createElement("dl");
    list.className = "diagnostics-list";
    const rows = [
      ["Title", proposed.title || "(none)"],
      ["Authors", (proposed.authors || []).join(", ") || "(none)"],
      ["Genres", (proposed.genres || []).join(", ") || "(none)"],
      ["Publisher", proposed.publisher || "(none)"],
      ["Published", proposed.published_date || "(none)"],
      ["Series", proposed.series_name ? proposed.series_name + (proposed.series_position ? " #" + proposed.series_position : "") : "(none)"],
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
    box.appendChild(list);

    let selectedCover = proposed.cover_url || "";
    const coverChoices = document.createElement("div");
    coverChoices.className = "cover-choices";
    box.appendChild(coverChoices);
    Bibliomia.renderCoverChoices(
      coverChoices,
      data.cover_candidates || [],
      selectedCover,
      (url) => { selectedCover = url; }
    );

    const fieldOverrides = {};
    const fieldOptionsContainer = document.createElement("div");
    fieldOptionsContainer.className = "metadata-review-options";
    box.appendChild(fieldOptionsContainer);
    Bibliomia.renderFieldOptions(
      fieldOptionsContainer,
      data.metadata_options || [],
      (field, value) => { fieldOverrides[field] = value; },
      { noneLabel: "None (keep current)" }
    );

    if (data.warnings && data.warnings.length) {
      const warn = document.createElement("p");
      warn.className = "meta";
      warn.textContent = data.warnings.join(" ");
      box.appendChild(warn);
    }

    const buttons = document.createElement("div");
    buttons.className = "row";
    buttons.style.marginTop = "0.75rem";
    const apply = document.createElement("button");
    apply.type = "button";
    apply.textContent = "Apply metadata";
    const cancel = document.createElement("button");
    cancel.type = "button";
    cancel.className = "secondary";
    cancel.textContent = "Cancel";
    buttons.appendChild(apply);
    buttons.appendChild(cancel);
    box.appendChild(buttons);
    container.appendChild(box);

    cancel.addEventListener("click", () => container.replaceChildren());
    apply.addEventListener("click", async () => {
      const selected = { ...proposed };
      for (const [field, value] of Object.entries(fieldOverrides)) {
        if (value === null) {
          if (field === "series") {
            selected.series_name = book.series_name || null;
            selected.series_position = book.series_position || null;
          } else if (field === "authors") {
            selected.authors = Array.isArray(book.authors) ? book.authors : [];
          } else if (field === "genres") {
            selected.genres = Array.isArray(book.genres) ? book.genres : [];
          } else {
            selected[field] = book[field] ?? null;
          }
        } else {
          Bibliomia.applyFieldToBook(selected, field, value);
        }
      }
      const payload = {
        title: selected.title,
        subtitle: selected.subtitle || null,
        authors: selected.authors || [],
        genres: selected.genres || [],
        publisher: selected.publisher || null,
        published_date: selected.published_date || null,
        series_name: selected.series_name || null,
        series_position: selected.series_position || null,
        cover_url: selectedCover || selected.cover_url || null,
        description: selected.description || null,
        metadata_source: data.source || selected.metadata_source || null,
      };
      const saved = await Bibliomia.api("v1/books/" + encodeURIComponent(bookId), {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      if (!saved.ok) { Bibliomia.showError(saved.error); return; }
      Bibliomia.showStatus("Metadata updated.");
      await openBookDetail(bookId);
      await loadBooks();
      await loadGenres();
    });
  }

  function addMetaField(container, label, value) {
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

  function copyStatusInfo(copy, book, loan) {
    if (copy.status === "available" && book.reference_only) {
      return { label: "Reference only", kind: "reference" };
    }
    if (copy.status === "checked_out") {
      if (loan && loan.is_overdue) return { label: "Overdue", kind: "overdue" };
      return { label: "Checked out", kind: "checked-out" };
    }
    if (copy.status === "available") return { label: "Available", kind: "available" };
    if (copy.status === "reference") return { label: "Reference only", kind: "reference" };
    return {
      label: String(copy.status || "unavailable").replace(/_/g, " "),
      kind: "unavailable",
    };
  }

  function copyRow(copy, book, options, loan) {
    options = options || {};
    const wrap = document.createElement("div");
    wrap.className = "copy-wrap";
    const row = document.createElement("div");
    row.className = "copy-row copy-row-detail";

    const info = document.createElement("div");
    info.className = "copy-info";
    const heading = document.createElement("div");
    heading.className = "copy-heading";
    const loc = document.createElement("span");
    loc.className = "copy-location";
    loc.textContent = copy.location ? copy.location.name : "No location";
    heading.appendChild(loc);

    const statusInfo = copyStatusInfo(copy, book, loan);
    const status = document.createElement("span");
    status.className = "copy-status status-" + statusInfo.kind;
    const dot = document.createElement("span");
    dot.className = "copy-status-dot";
    dot.setAttribute("aria-hidden", "true");
    const statusLabel = document.createElement("span");
    statusLabel.textContent = statusInfo.label;
    status.appendChild(dot);
    status.appendChild(statusLabel);
    heading.appendChild(status);
    info.appendChild(heading);

    const metaParts = [];
    if (copy.status === "checked_out" && loan) {
      const borrowerName = (loan.borrower && loan.borrower.display_name) || "Unknown borrower";
      metaParts.push("Borrowed by " + borrowerName);
      metaParts.push(loan.due_at ? "Due " + formatLoanDate(loan.due_at) : "No due date");
    }
    if (book.reference_only && copy.status === "available") {
      metaParts.push("Not available for checkout");
    }
    if (copy.owner_name) metaParts.push("Owned by " + copy.owner_name);
    if (copy.inventory_code) metaParts.push("Inventory " + copy.inventory_code);
    if (metaParts.length) {
      const meta = document.createElement("p");
      meta.className = "copy-meta";
      meta.textContent = metaParts.join(" · ");
      info.appendChild(meta);
    }
    row.appendChild(info);

    const actions = document.createElement("div");
    actions.className = "copy-actions";
    row.appendChild(actions);

    const actionArea = document.createElement("div");
    actionArea.className = "copy-action-area hidden";

    if (copy.status === "available" && !book.reference_only) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "copy-primary";
      btn.textContent = "Check out";
      btn.addEventListener("click", () => {
        actionArea.classList.remove("hidden");
        renderCheckoutForm(actionArea, copy, book);
      });
      actions.appendChild(btn);
      if (options.highlightCopyId === copy.id && options.action === "checkout") {
        actionArea.classList.remove("hidden");
        renderCheckoutForm(actionArea, copy, book);
      }
    } else if (copy.status === "checked_out") {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "copy-primary";
      btn.textContent = "Return";
      btn.addEventListener("click", () => doReturn(copy, book, actionArea));
      actions.appendChild(btn);
      if (options.highlightCopyId === copy.id && options.action === "return") {
        // auto-focus return action
        setTimeout(() => doReturn(copy, book, actionArea), 0);
      }
    } else if (copy.status !== "available" && copy.status !== "reference") {
      const p = document.createElement("p");
      p.className = "copy-unavailable";
      p.textContent = "Not available for checkout.";
      actions.appendChild(p);
    }

    const historyBtn = document.createElement("button");
    historyBtn.type = "button";
    historyBtn.className = "copy-quiet";
    historyBtn.textContent = "History";
    historyBtn.addEventListener("click", () => {
      actionArea.classList.remove("hidden");
      renderCopyHistory(actionArea, copy);
    });
    actions.appendChild(historyBtn);

    if (access.role === "admin") {
      const moveBtn = document.createElement("button");
      moveBtn.type = "button";
      moveBtn.className = "copy-quiet";
      moveBtn.textContent = "Move";
      moveBtn.addEventListener("click", () => {
        actionArea.classList.remove("hidden");
        renderMoveForm(actionArea, copy, book);
      });
      actions.appendChild(moveBtn);

      const removeBtn = document.createElement("button");
      removeBtn.type = "button";
      removeBtn.className = "copy-quiet danger-quiet";
      removeBtn.textContent = "Remove";
      removeBtn.addEventListener("click", () => {
        actionArea.classList.remove("hidden");
        renderRemoveForm(actionArea, copy, book);
      });
      actions.appendChild(removeBtn);
    }

    wrap.appendChild(row);
    wrap.appendChild(actionArea);
    return wrap;
  }

  function formatHistoryDate(value) {
    if (!value) return null;
    const date = new Date(value);
    if (Number.isNaN(date.getTime())) return String(value);
    return date.toLocaleString();
  }

  async function renderCopyHistory(container, copy) {
    container.replaceChildren();
    const form = document.createElement("div");
    form.className = "checkout-form";
    const heading = document.createElement("p");
    heading.className = "field";
    const strong = document.createElement("strong");
    strong.textContent = "Loan history";
    heading.appendChild(strong);
    form.appendChild(heading);
    container.appendChild(form);

    const result = await Bibliomia.api("v1/loans?copy_id=" + encodeURIComponent(copy.id));
    if (!result.ok) {
      const error = document.createElement("p");
      error.className = "meta";
      error.textContent = result.error;
      form.appendChild(error);
      return;
    }
    const loans = result.data || [];
    if (!loans.length) {
      const empty = document.createElement("p");
      empty.className = "meta";
      empty.textContent = "No loans recorded for this copy.";
      form.appendChild(empty);
    } else {
      const list = document.createElement("ul");
      list.className = "history-list";
      for (const loan of loans) {
        const item = document.createElement("li");
        const borrowerName = (loan.borrower && loan.borrower.display_name) || "Unknown borrower";
        const parts = [
          "Checked out: " + (formatHistoryDate(loan.checked_out_at) || "unknown"),
          loan.due_at ? "Due: " + formatHistoryDate(loan.due_at) : null,
          loan.returned_at ? "Returned: " + formatHistoryDate(loan.returned_at) : "Still checked out",
          loan.checkout_note ? "Checkout note: " + loan.checkout_note : null,
          loan.return_note ? "Return note: " + loan.return_note : null,
        ].filter(Boolean);
        item.textContent = borrowerName + " — " + parts.join(" · ");
        list.appendChild(item);
      }
      form.appendChild(list);
    }
    const close = document.createElement("button");
    close.type = "button";
    close.className = "secondary";
    close.textContent = "Close";
    close.addEventListener("click", () => { container.classList.add("hidden"); container.replaceChildren(); });
    form.appendChild(close);
  }

  function renderMoveForm(container, copy, book) {
    container.replaceChildren();
    const form = document.createElement("div");
    form.className = "checkout-form";
    const title = document.createElement("p");
    title.className = "field";
    const strong = document.createElement("strong");
    strong.textContent = "Move this copy";
    title.appendChild(strong);
    form.appendChild(title);

    const label = document.createElement("label");
    label.className = "form-label";
    label.textContent = "New location";
    const select = document.createElement("select");
    for (const loc of locationsCache) {
      const opt = document.createElement("option");
      opt.value = String(loc.id);
      opt.textContent = loc.name;
      if (copy.location && loc.id === copy.location.id) opt.selected = true;
      select.appendChild(opt);
    }
    if (!locationsCache.length) {
      const opt = document.createElement("option");
      opt.value = "";
      opt.textContent = "No locations available";
      select.appendChild(opt);
      select.disabled = true;
    }
    form.appendChild(label);
    form.appendChild(select);

    const buttons = document.createElement("div");
    buttons.className = "row";
    buttons.style.marginTop = "0.75rem";
    const submit = document.createElement("button");
    submit.type = "button";
    submit.textContent = "Save location";
    const cancel = document.createElement("button");
    cancel.type = "button";
    cancel.className = "secondary";
    cancel.textContent = "Cancel";
    buttons.appendChild(submit);
    buttons.appendChild(cancel);
    form.appendChild(buttons);
    container.appendChild(form);

    cancel.addEventListener("click", () => { container.classList.add("hidden"); container.replaceChildren(); });
    submit.addEventListener("click", async () => {
      const locationId = Number(select.value);
      if (!locationId) { Bibliomia.showError("Select a location."); return; }
      const result = await Bibliomia.api("v1/copies/" + encodeURIComponent(copy.id), {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ location_id: locationId }),
      });
      if (!result.ok) { Bibliomia.showError(result.error); return; }
      Bibliomia.showStatus("Copy moved.");
      await openBookDetail(book.id);
      await loadBooks();
      Bibliomia.loadSummary();
    });
  }

  function renderRemoveForm(container, copy, book) {
    container.replaceChildren();
    const form = document.createElement("div");
    form.className = "checkout-form";
    const title = document.createElement("p");
    title.className = "field";
    const strong = document.createElement("strong");
    strong.textContent = "Remove this copy?";
    title.appendChild(strong);
    form.appendChild(title);

    const note = document.createElement("p");
    note.className = "meta";
    note.textContent = "This removes this physical copy from the library. If it is the last copy of this book, the book record will also be removed. This cannot be undone.";
    form.appendChild(note);

    const buttons = document.createElement("div");
    buttons.className = "row";
    buttons.style.marginTop = "0.75rem";
    const submit = document.createElement("button");
    submit.type = "button";
    submit.className = "danger";
    submit.textContent = "Remove copy";
    const cancel = document.createElement("button");
    cancel.type = "button";
    cancel.className = "secondary";
    cancel.textContent = "Cancel";
    buttons.appendChild(submit);
    buttons.appendChild(cancel);
    form.appendChild(buttons);
    container.appendChild(form);

    cancel.addEventListener("click", () => { container.classList.add("hidden"); container.replaceChildren(); });
    submit.addEventListener("click", async () => {
      const result = await Bibliomia.api("v1/copies/" + encodeURIComponent(copy.id), { method: "DELETE" });
      if (!result.ok) { Bibliomia.showError(result.error); return; }
      if (result.data && result.data.book_deleted) {
        Bibliomia.closeSheet("book-sheet");
        Bibliomia.showStatus("Copy removed. The book record was also removed because no copies remain.");
        await loadGenres();
      } else {
        Bibliomia.showStatus("Copy removed.");
        await openBookDetail(book.id);
      }
      await loadBooks();
      Bibliomia.loadSummary();
    });
  }

  function renderCheckoutForm(container, copy, book) {
    container.replaceChildren();
    const form = document.createElement("div");
    form.className = "checkout-form";
    const title = document.createElement("p");
    title.className = "field";
    title.innerHTML = "<strong>Check out this copy</strong>";
    form.appendChild(title);

    const nameLabel = document.createElement("label"); nameLabel.textContent = "Borrower name"; nameLabel.className = "form-label";
    const nameInput = document.createElement("input"); nameInput.type = "text"; nameInput.placeholder = "Full name";
    form.appendChild(nameLabel); form.appendChild(nameInput);

    const contactRow = document.createElement("div"); contactRow.className = "row";
    const phone = document.createElement("input"); phone.type = "tel"; phone.placeholder = "Phone";
    const email = document.createElement("input"); email.type = "email"; email.placeholder = "Email";
    contactRow.appendChild(phone); contactRow.appendChild(email);
    form.appendChild(contactRow);

    const dueLabel = document.createElement("label"); dueLabel.textContent = "Due date (optional)"; dueLabel.className = "form-label";
    const due = document.createElement("input"); due.type = "date";
    form.appendChild(dueLabel); form.appendChild(due);

    const hint = document.createElement("p"); hint.className = "hint"; hint.textContent = "New borrowers need a phone or email.";
    form.appendChild(hint);

    const buttons = document.createElement("div"); buttons.className = "row"; buttons.style.marginTop = "0.75rem";
    const submit = document.createElement("button"); submit.type = "button"; submit.textContent = "Confirm checkout";
    const cancel = document.createElement("button"); cancel.type = "button"; cancel.className = "secondary"; cancel.textContent = "Cancel";
    buttons.appendChild(submit); buttons.appendChild(cancel);
    form.appendChild(buttons);

    cancel.addEventListener("click", () => { container.classList.add("hidden"); container.replaceChildren(); });
    submit.addEventListener("click", async () => {
      const displayName = nameInput.value.trim();
      if (!displayName) { Bibliomia.showError("Enter the borrower's name."); return; }
      const result = await Bibliomia.api("v1/loans", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          copy_id: copy.id,
          borrower: { display_name: displayName, phone: phone.value.trim() || null, email: email.value.trim() || null },
          due_at: due.value || null,
        }),
      });
      if (!result.ok) { Bibliomia.showError(result.error); return; }
      Bibliomia.showStatus("Checked out to " + (result.data.borrower ? result.data.borrower.display_name : displayName) + ".");
      Bibliomia.closeSheet("book-sheet");
      Bibliomia.loadSummary(document.getElementById("summary"));
      loadBooks();
    });

    container.appendChild(form);
  }

  async function doReturn(copy, book, container) {
    // find active loan for this copy
    const loansRes = await Bibliomia.api("v1/loans/active");
    if (!loansRes.ok) { Bibliomia.showError(loansRes.error); return; }
    const loan = (loansRes.data || []).find((l) => l.copy_id === copy.id);
    if (!loan) {
      Bibliomia.showError("No active loan found for this copy.");
      return;
    }
    container.replaceChildren();
    container.classList.remove("hidden");
    const box = document.createElement("div");
    box.className = "checkout-form";
    const p = document.createElement("p");
    p.innerHTML = "<strong>Return this copy?</strong>";
    box.appendChild(p);
    const who = document.createElement("p");
    who.className = "meta";
    who.textContent = "Borrowed by " + ((loan.borrower && loan.borrower.display_name) || "someone") + ". Reshelve at " + ((copy.location && copy.location.name) || "its location") + ".";
    box.appendChild(who);
    const buttons = document.createElement("div"); buttons.className = "row"; buttons.style.marginTop = "0.75rem";
    const confirm = document.createElement("button"); confirm.type = "button"; confirm.textContent = "Confirm return";
    const cancel = document.createElement("button"); cancel.type = "button"; cancel.className = "secondary"; cancel.textContent = "Cancel";
    buttons.appendChild(confirm); buttons.appendChild(cancel);
    box.appendChild(buttons);
    cancel.addEventListener("click", () => { container.classList.add("hidden"); container.replaceChildren(); });
    confirm.addEventListener("click", async () => {
      const result = await Bibliomia.api("v1/loans/" + loan.id + "/return", { method: "POST", headers: {"Content-Type":"application/json"}, body: "{}" });
      if (!result.ok) { Bibliomia.showError(result.error); return; }
      Bibliomia.showStatus("Returned. Reshelve at " + ((copy.location && copy.location.name) || "its location") + ".");
      Bibliomia.closeSheet("book-sheet");
      Bibliomia.loadSummary(document.getElementById("summary"));
      loadBooks();
    });
    container.appendChild(box);
  }

  async function processScan(text, meta) {
    clearScanStatus();
    scanResult.classList.add("hidden");
    scanResult.replaceChildren();
    if (manualInput) manualInput.value = "";
    const resolved = await Bibliomia.api("v1/books/resolve", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ isbn: text }),
    });
    if (!resolved.ok) { showScanError(resolved.error); return; }
    const data = resolved.data;

    if (!data.isbn_13) {
      showScanMessage(data.warnings && data.warnings.length ? data.warnings.join(" ") : "That barcode isn't an ISBN. Enter the ISBN manually.", "warning");
      return;
    }

    const copiesRes = await Bibliomia.api("v1/copies?isbn=" + encodeURIComponent(data.isbn_13));
    if (!copiesRes.ok) { showScanError(copiesRes.error); return; }
    const copies = copiesRes.data || [];

    if (copies.length === 0) {
      if (data.found_existing && data.book && data.book.id) {
        clearScanStatus();
        Bibliomia.closeSheet("scan-sheet");
        openBookDetail(data.book.id);
        if (meta && meta.source === "ocr") {
          Bibliomia.showStatus("Read printed ISBN " + text + " from the image.");
        }
        return;
      }
      showNotFound(data);
      if (meta && meta.source === "ocr" && scanStatus) {
        scanStatus.textContent = "Read printed ISBN " + text + " from the image.";
        scanStatus.className = "banner";
        scanStatus.classList.remove("hidden");
      }
      return;
    }

    // Known book with copies: open detail and highlight actionable copy.
    const bookId = copies[0].book_id;
    const checkedOut = copies.find((c) => c.status === "checked_out");
    const available = copies.find((c) => c.status === "available");
    const action = checkedOut ? { action: "return", highlightCopyId: checkedOut.id } : (available ? { action: "checkout", highlightCopyId: available.id } : {});
    clearScanStatus();
    Bibliomia.closeSheet("scan-sheet");
    openBookDetail(bookId, action);
    if (meta && meta.source === "ocr") {
      Bibliomia.showStatus("Read printed ISBN " + text + " from the image.");
    }
  }

  function showNotFound(data) {
    scanResult.replaceChildren();
    scanResult.classList.remove("hidden");
    const card = document.createElement("div");
    card.className = "card warning";
    const p = document.createElement("p");
    p.className = "card-title";
    p.textContent = "No copies of this book in your library yet.";
    card.appendChild(p);
    if (data.book && data.book.title) {
      const t = document.createElement("p");
      t.textContent = "Found metadata: " + data.book.title;
      card.appendChild(t);
    }
    if (access.can_add_copy) {
      const a = document.createElement("a");
      a.className = "button-link";
      a.href = "add?isbn=" + encodeURIComponent(data.isbn_13 || "");
      a.textContent = "Add this book";
      card.appendChild(a);
    }
    scanResult.appendChild(card);
  }

  function showScanMessage(message, kind) {
    scanResult.replaceChildren();
    scanResult.classList.remove("hidden");
    const card = document.createElement("div");
    card.className = "card" + (kind === "warning" ? " warning" : "");
    const p = document.createElement("p");
    p.textContent = message;
    card.appendChild(p);
    scanResult.appendChild(card);
  }

  async function initializeLibrary() {
    loadOwners();
    applyPendingUrlSelections();
    await Promise.all([loadLocations(), loadGenres()]);
    applyPendingUrlSelections();
    renderActiveFilters();
    syncUrlState("replace");
    Bibliomia.loadSummary(document.getElementById("summary"));
    await loadBrowse();
    const deepBookId = Number(new URLSearchParams(window.location.search).get("book"));
    if (deepBookId) openBookDetail(deepBookId);
  }
  initializeLibrary();
}
