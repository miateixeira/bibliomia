(function () {
  var STORAGE_KEY = "bibliomia.theme";

  function readStored() {
    try {
      var v = localStorage.getItem(STORAGE_KEY);
      if (v === "light" || v === "dark") return v;
    } catch (e) {}
    return null;
  }

  function detectHaTheme() {
    try {
      if (window.parent && window.parent !== window) {
        var pdoc = window.parent.document.documentElement;
        var styles = window.parent.getComputedStyle(pdoc);
        var bg = (styles.getPropertyValue("--primary-background-color") || "").trim();
        if (bg) {
          var rgb = parseColor(bg);
          if (rgb) {
            var lum = (0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2]) / 255;
            return lum < 0.5 ? "dark" : "light";
          }
        }
        // Fallback: HA sets "dark" class/attribute in some setups.
        if (pdoc.classList.contains("dark") || pdoc.getAttribute("data-theme") === "dark") return "dark";
      }
    } catch (e) {}
    return null;
  }

  function parseColor(value) {
    if (!value) return null;
    value = value.trim();
    if (value[0] === "#") {
      var hex = value.slice(1);
      if (hex.length === 3) hex = hex[0] + hex[0] + hex[1] + hex[1] + hex[2] + hex[2];
      if (hex.length === 6) {
        return [parseInt(hex.slice(0, 2), 16), parseInt(hex.slice(2, 4), 16), parseInt(hex.slice(4, 6), 16)];
      }
      if (hex.length === 8) {
        return [parseInt(hex.slice(0, 2), 16), parseInt(hex.slice(2, 4), 16), parseInt(hex.slice(4, 6), 16)];
      }
    }
    var m = value.match(/rgba?\(\s*(\d+)[,\s]+(\d+)[,\s]+(\d+)/);
    if (m) return [parseInt(m[1], 10), parseInt(m[2], 10), parseInt(m[3], 10)];
    return null;
  }

  function resolveTheme() {
    var stored = readStored();
    if (stored) return { theme: stored, source: "stored" };
    var ha = detectHaTheme();
    if (ha) return { theme: ha, source: "ha" };
    return { theme: "dark", source: "default" };
  }

  function applyTheme(theme, persist) {
    document.documentElement.dataset.theme = theme;
    if (persist) {
      try { localStorage.setItem(STORAGE_KEY, theme); } catch (e) {}
    }
    var isDark = theme === "dark";
    var meta = document.querySelector('meta[name="theme-color"]');
    if (!meta) {
      meta = document.createElement("meta");
      meta.name = "theme-color";
      document.head.appendChild(meta);
    }
    meta.setAttribute("content", isDark ? "#151512" : "#f4eee2");
    var btn = document.getElementById("theme-toggle");
    if (btn) {
      var label = isDark ? "Light mode" : "Dark mode";
      var icon = isDark ? "sun" : "moon";
      btn.innerHTML = '<svg class="icon" aria-hidden="true" focusable="false"><use href="static/icons.svg#icon-' + icon + '"></use></svg><span class="theme-toggle-label">' + label + '</span>';
      btn.setAttribute("aria-pressed", isDark ? "true" : "false");
      btn.setAttribute("aria-label", label);
      btn.title = isDark ? "Switch to light mode" : "Switch to dark mode";
    }
  }

  function toggleTheme() {
    var current = document.documentElement.dataset.theme || "dark";
    applyTheme(current === "dark" ? "light" : "dark", true);
  }

  // Apply immediately to avoid flash. Don't persist auto-detected/default choice.
  var initial = resolveTheme();
  document.documentElement.dataset.theme = initial.theme;

  document.addEventListener("DOMContentLoaded", function () {
    applyTheme(document.documentElement.dataset.theme || initial.theme, false);
    var btn = document.getElementById("theme-toggle");
    if (btn) btn.addEventListener("click", toggleTheme);
  });

  window.BibliomiaTheme = { applyTheme: applyTheme, toggleTheme: toggleTheme };
})();
