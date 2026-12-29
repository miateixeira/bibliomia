Bibliomia.initAccess();
const menuButton = document.getElementById('menu-button');
const headerMenu = document.getElementById('header-menu');
if (menuButton && headerMenu) {
  menuButton.addEventListener('click', () => {
    const open = headerMenu.classList.toggle('hidden');
    menuButton.setAttribute('aria-expanded', open ? 'false' : 'true');
  });
  document.addEventListener('click', (e) => {
    if (!headerMenu.contains(e.target) && !menuButton.contains(e.target)) {
      headerMenu.classList.add('hidden');
      menuButton.setAttribute('aria-expanded', 'false');
    }
  });
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape' && !headerMenu.classList.contains('hidden')) {
      headerMenu.classList.add('hidden');
      menuButton.setAttribute('aria-expanded', 'false');
      menuButton.focus({ preventScroll: true });
    }
  });
}
const form = document.getElementById("location-form");
const nameInput = document.getElementById("location-name");
const codeInput = document.getElementById("location-code");
const notesInput = document.getElementById("location-notes");
const listEl = document.getElementById("locations-list");

const showStatus = Bibliomia.showStatus;
const showError = Bibliomia.showError;
const hideStatus = Bibliomia.hideStatus;

nameInput.addEventListener("input", () => {
  if (!codeInput.dataset.touched) {
    codeInput.value = slugify(nameInput.value);
  }
});
codeInput.addEventListener("input", () => {
  codeInput.dataset.touched = "true";
});

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  hideStatus();
  const payload = {
    name: nameInput.value.trim(),
    code: codeInput.value.trim(),
    notes: notesInput.value.trim() || null,
    active: true,
  };
  const result = await Bibliomia.api("v1/locations", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!result.ok) {
    showError(result.error);
    return;
  }
  showStatus("Location added: " + result.data.name);
  form.reset();
  delete codeInput.dataset.touched;
  loadLocations();
});

async function loadLocations() {
  if (listEl) {
    listEl.replaceChildren();
    const loading = document.createElement("p");
    loading.className = "state-message";
    loading.textContent = "Loading locations...";
    listEl.appendChild(loading);
  }
  const result = await Bibliomia.api("v1/locations?include_inactive=true");
  if (!result.ok) {
    if (listEl) {
      listEl.replaceChildren();
      const retry = document.createElement("button");
      retry.type = "button";
      retry.className = "secondary";
      retry.textContent = "Try again";
      retry.addEventListener("click", loadLocations);
      listEl.appendChild(retry);
    }
    showError(result.error);
    return;
  }
  renderLocations(result.data || []);
}

function renderLocations(locations) {
  listEl.replaceChildren();
  if (!locations.length) {
    const p = document.createElement("p");
    p.className = "state-message";
    p.textContent = "No locations yet. Add one above (e.g. Living Room / living-room).";
    listEl.appendChild(p);
    return;
  }
  for (const location of locations) {
    const row = document.createElement("div");
    row.className = "location-row" + (location.active ? "" : " inactive");

    const name = document.createElement("span");
    name.className = "location-name";
    name.textContent = location.name;
    row.appendChild(name);

    const code = document.createElement("code");
    code.className = "location-code";
    code.textContent = location.code;
    row.appendChild(code);

    const notes = document.createElement("span");
    notes.className = "location-notes";
    notes.textContent = location.notes || "—";
    row.appendChild(notes);

    const status = document.createElement("span");
    status.className = "location-status " + (location.active ? "status-active" : "status-inactive");
    status.textContent = location.active ? "Active" : "Inactive";
    row.appendChild(status);

    const actions = document.createElement("div");
    actions.className = "location-actions";

    const toggle = document.createElement("button");
    toggle.type = "button";
    toggle.className = "secondary location-action";
    toggle.textContent = location.active ? "Deactivate" : "Activate";
    toggle.setAttribute("aria-label", toggle.textContent + " " + location.name);
    toggle.addEventListener("click", () => toggleLocation(location));
    actions.appendChild(toggle);

    const remove = document.createElement("button");
    remove.type = "button";
    remove.className = "danger-quiet location-action location-delete";
    remove.textContent = "Delete";
    remove.setAttribute("aria-label", "Delete " + location.name);
    remove.addEventListener("click", () => showDeleteLocationConfirm(row, location));
    actions.appendChild(remove);
    row.appendChild(actions);

    const actionArea = document.createElement("div");
    actionArea.className = "location-action-area hidden";
    row.appendChild(actionArea);

    listEl.appendChild(row);
  }
}

function showDeleteLocationConfirm(row, location) {
  const area = row.querySelector(".location-action-area");
  if (!area) return;
  area.replaceChildren();
  area.classList.remove("hidden");
  const prompt = document.createElement("p");
  prompt.className = "meta";
  prompt.textContent = 'Delete "' + location.name + '"? This cannot be undone.';
  area.appendChild(prompt);
  const buttons = document.createElement("div");
  buttons.className = "row";
  const confirm = document.createElement("button");
  confirm.type = "button";
  confirm.className = "danger";
  confirm.textContent = "Confirm delete";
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
    hideStatus();
    const result = await Bibliomia.api("v1/locations/" + location.id, { method: "DELETE" });
    if (!result.ok) {
      confirm.disabled = false;
      showError(result.error);
      return;
    }
    showStatus('Deleted location "' + location.name + '".');
    loadLocations();
  });
}

async function toggleLocation(location) {
  hideStatus();
  const result = await Bibliomia.api("v1/locations/" + location.id, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      name: location.name,
      code: location.code,
      notes: location.notes,
      sort_order: location.sort_order || 0,
      active: !location.active,
    }),
  });
  if (!result.ok) {
    showError(result.error);
    return;
  }
  showStatus((result.data.active ? "Activated " : "Deactivated ") + result.data.name + ".");
  loadLocations();
}

function slugify(value) {
  return value
    .toLowerCase()
    .trim()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "")
    .slice(0, 100);
}

loadLocations();
