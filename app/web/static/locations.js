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
    loading.className = "meta";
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
    p.className = "meta";
    p.textContent = "No locations yet. Add one above (e.g. Living Room / living-room).";
    listEl.appendChild(p);
    return;
  }
  for (const location of locations) {
    const row = document.createElement("div");
    row.className = "copy-row";
    const info = document.createElement("div");
    info.className = "copy-info";
    const name = document.createElement("p");
    name.textContent = location.name + (location.active ? "" : " (inactive)");
    info.appendChild(name);
    const meta = document.createElement("p");
    meta.className = "copy-status";
    meta.textContent = "code: " + location.code + (location.notes ? " · " + location.notes : "");
    info.appendChild(meta);
    row.appendChild(info);

    const button = document.createElement("button");
    button.type = "button";
    button.textContent = location.active ? "Deactivate" : "Activate";
    button.addEventListener("click", () => toggleLocation(location));
    row.appendChild(button);
    listEl.appendChild(row);
  }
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
