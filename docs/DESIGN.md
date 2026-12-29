# Bibliomia design system

Status: Active (v0.4.0 foundation)

Bibliomia uses a flat, editorial catalog style built around the **Pine & Brass
Bookmark House** identity. Dark mode is the default and uses a warm neutral
charcoal canvas; light mode uses warm parchment. The interface should feel
utilitarian and bookish, like a well-kept library catalogue, not a stack of
rounded app cards.

## Principles

- **Charcoal by default.** Dark mode is the primary presentation; light mode is
  a warm parchment alternative, not pure white.
- **Flat utility geometry.** Controls, covers, tags, and inputs use 2px radii.
  Sheets use 3px radii. No pill controls, oversized rounded cards, gradients,
  glass effects, or decorative illustrations.
- **Editorial type pairing.** Fraunces carries the wordmark, headings, and book
  titles; DM Sans carries UI labels, controls, metadata, and body copy.
- **Quiet hierarchy.** Hairline borders, rules, spacing, and restrained accents
  do more work than shadows or backgrounds.
- **Pine-tinted accents.** Pine-tinted active, selected, hover, chip, and banner
  surfaces bring the brand pine into the charcoal/parchment shell while the
  header and panels keep their neutral surfaces.
- **Status is never color-only.** Availability, overdue, warning, and error
  states pair color with text and/or a marker.
- **Local by default.** Fonts and icons ship with the app; no external font
  requests are made.

## Color tokens

All shared tokens live at the top of `app/web/static/style.css` and are consumed
by every page. Do not hard-code theme colors in component rules.

### Dark theme (default)

| Token | Value | Role |
| --- | --- | --- |
| `--bg` | `#151512` | Warm neutral charcoal page canvas |
| `--surface` / `--card` | `#1d1d19` | Panels, sheets, menus |
| `--surface-raised` | `#24241f` | Quiet raised surfaces |
| `--surface-hover` | `#2c2b25` | Hover background |
| `--border` | `#36352f` | Hairline dividers and borders |
| `--border-strong` | `#4d4b43` | Control borders |
| `--ink` | `#f4eddf` | Primary text |
| `--muted` | `#b3afa2` | Secondary text |
| `--faint` | `#98948a` | Placeholder and disabled text |
| `--accent` | `#d99a4e` | Brass primary action and active accent |
| `--accent-ink` | `#1e2a28` | Text on brass primary actions |
| `--pine-tint` / `--pine-border` | `#1f332d` / `#3c5a4e` | Pine selected/active surfaces |
| `--banner-bg` / `--banner-border` | `#1f2e29` / `#385549` | Pine-tinted informational banner |

### Light theme

| Token | Value | Role |
| --- | --- | --- |
| `--bg` | `#f4eee2` | Warm parchment page canvas |
| `--surface` / `--card` | `#fffbf3` | Panels, sheets, menus |
| `--surface-raised` | `#faf4e8` | Quiet raised surfaces |
| `--surface-hover` / `--hover-bg` | `#efe6d5` | Hover background |
| `--border` | `#d8cebb` | Hairline dividers and borders |
| `--border-strong` | `#b7aa93` | Control borders |
| `--ink` | `#1e2a28` | Primary text |
| `--muted` | `#5f6a62` | Secondary text |
| `--faint` | `#69655c` | Placeholder and disabled text |
| `--accent` | `#214e43` | Pine primary action and active accent |
| `--accent-ink` | `#f7f0df` | Text on pine primary actions |
| `--pine-tint` / `--pine-border` | `#e2eee7` / `#b9d1c4` | Pine selected/active surfaces |

### Brand accents

| Role | Value |
| --- | --- |
| Pine | `#214e43` |
| Brass | `#d99a4e` |
| Cream | `#f7f0df` |
| Parchment | `#cfc3aa` |
| Terracotta | `#c46b4d` |

Terracotta and error tokens pair with text labels; danger actions use the
dedicated `--danger` / `--danger-ink` tokens for readable contrast in both
themes.

## Typography

Fonts are bundled locally under `app/web/static/fonts/` as WOFF2 with their SIL
Open Font License files:

- **Fraunces** (`fraunces-latin.woff2`, `fraunces-latin-ext.woff2`) — wordmark,
  page headings, sheet titles, and book titles.
- **DM Sans** (`dm-sans-latin.woff2`, `dm-sans-latin-ext.woff2`) — all UI
  controls, labels, metadata, and body copy.

Fallbacks are `Georgia, "Times New Roman", serif` for display and
`system-ui, -apple-system, "Segoe UI", Roboto, sans-serif` for UI. Numerals use
`font-variant-numeric: tabular-nums` for aligned dates, counts, and codes.

## Geometry and surfaces

- `--radius-sm: 2px` — buttons, inputs, selects, textareas, tags, covers, copy
  rows.
- `--radius-lg: 3px` — sheets/dialogs.
- Hairline borders use `1px solid var(--border)`; stronger control borders use
  `var(--border-strong)`.
- Shadows are off by default (`--shadow: none`). Popovers and sheets may use the
  single `--shadow-pop` token for separation.
- No pill shapes (`999px`), no 8–16px card radii, no gradient fills.

## Icons

A single inline SVG sprite, `app/web/static/icons.svg`, provides the UI icon
set (menu, scan, search, filter, close, sun/moon, chevrons, book, shelf,
return, history, plus, check, alert, info). Icons use 24×24 viewBoxes, stroke
width `1.75`, rounded caps/joins, and inherit `currentColor` through the `.icon`
class. Glyphs such as `☰` and `✕` are not used in UI controls.

## Component rules

### Buttons

- **Primary:** filled `--accent` (brass in dark mode, pine in light mode) with
  `--accent-ink`. One primary action per view or card area.
- **Secondary:** transparent with `--border-strong` border and `--ink` text;
  hover uses a pine-tinted surface/border.
- **Quiet/inline:** text or inline link treatment without heavy chrome.
- **Danger:** `--danger` fill/outline with `--danger-ink` and explicit wording;
  destructive actions keep inline confirmation.
- **Icon buttons:** square targets with accessible `aria-label`; use the SVG
  sprite.

### Inputs and labels

Inputs, selects, and textareas use `--surface`, `--border-strong`, 2px radii,
and `--ink`; placeholders use `--faint`. Labels are DM Sans, `0.875rem`, weight
500, `--muted`. Visible focus uses the `--focus` token (`#214e43` light,
`#f0c785` dark) at 2px with offset.

### Banners and status

Informational banners use `--banner-bg` / `--banner-ink` / `--banner-border`.
Errors use `--error-bg` / `--error-ink`. Statuses pair text with a dot, rule, or
label so meaning never depends on color alone. Empty, loading, and error states
are plain text/lines without illustrations or shimmer.

### Tabs, tags, and filters

Tabs are underlined or square segmented controls, not pills. Active segmented
tabs use a pine-tinted surface with an accent underline. Filter tags are compact
2px rectangles with a clear icon button. Active state uses pine tint plus text
weight/border/underline, not color alone.

### Sheets

Sheets use `--surface` with 3px radii, a sticky compact header, a close icon
button, and visible focus. Desktop dialogs are centered; mobile sheets rise from
the bottom. Focus is trapped while open and restored on close.

## Theme behavior and browser chrome

`app/web/static/theme.js` resolves theme in this order:

1. Stored user preference (`localStorage["bibliomia.theme"]`).
2. Home Assistant parent theme detection when embedded in an ingress iframe.
3. Dark default.

The script sets `data-theme` before stylesheet rendering to avoid flash. It also
updates `<meta name="theme-color">` to `#151512` in dark mode and `#f4eee2` in
light mode, and swaps the theme menu control between sun and moon icons.

## Accessibility

- All interactive controls are keyboard reachable with visible `:focus-visible`
  rings in both themes.
- Icon-only controls have accessible labels.
- Touch targets stay at least 40–44px on mobile where practical.
- `prefers-reduced-motion` removes non-essential transitions.
- Text/background pairs target WCAG AA contrast.
