# Bibliomia release notes

## 1.0.2

Released: 2026-12-29

Bibliomia 1.0.2 is a launch-prep release focused on UI polish, documentation
and presentation, and removing legacy maintenance/development leftovers.

### Highlights

- **Launch-ready README:** refreshed screenshots with real book covers in a compact 2×2 grid (Library grid, Book detail, Add Book metadata review, and Locations), a My Home Assistant one-click install link, and an FAQ.
- **Documentation terminology:** install steps now point to Home Assistant's **Settings → Apps → Install app** (with older Add-ons wording noted), and README badges use the Pine & Brass palette with a Ko-fi donation link.
- **Header and sticky controls:** restored the neutral surface header (charcoal in dark mode, parchment in light mode) while keeping pine-tinted active tabs, filter chips, hover surfaces, banners, and selected states. The app header and Library search/filter/sort controls now stay sticky together, with the Add Book copy panel offset safely below the header.
- **Dropdown polish:** all selects now use the custom theme-aware chevron with consistent right padding, including Add Book location/owner, Manage copies, and Book detail Move copy.
- **Cleanup:** removed the **Clean genres** admin action (genres already normalize on edit/save and metadata import), removed legacy standalone Docker/Caddy deployment files and the unused add-on build file, and deleted dead CSS, unused icons, unused helpers, and stale documentation references.
- **Social preview:** added `docs/branding/social-preview.png` for GitHub's repository social preview.

### Upgrade notes

- No database schema migrations or add-on option changes are included in 1.0.2; existing data in `/data/bibliomia.db` is preserved.
- Back up `/data/bibliomia.db` (and any WAL/SHM files) before updating as a good practice.
- After updating, confirm the header menu shows **Bibliomia v1.0.2** and `GET /health` reports `"version": "1.0.2"`. If the Home Assistant app still shows an older cached layout, clear the app cache or open Bibliomia in a normal browser once and reopen the sidebar panel.
- The optional guest port remains LAN-only; do not expose it to the public internet.
- The old standalone Docker/Caddy deployment files have been removed; the supported installation is the Home Assistant app/add-on.

## 1.0.1

Released: 2026-12-29

Bibliomia 1.0.1 polishes the Library and Add Book workflows, brings more of
the brand's deep pine into the UI, and adds permanent deletion for unused
locations.

### Highlights

- **Library and Book detail polish:** filter/sort/density selects use inset
  theme-aware chevrons, Grid cards have a clean hover state with readable
  metadata, the visible "Compactness" label is removed (kept as an accessible
  label), author/series links close the detail sheet before showing filtered
  results, and the whole app header is sticky instead of the Library controls.
- **More pine:** the sticky app header uses deep pine in both themes, with
  pine-tinted active segmented tabs, filter chips, secondary/filter hover,
  selected surfaces, and informational banners.
- **Permanent location deletion:** the Locations page has a confirmed Delete
  action for unused locations. The API rejects deletion while copies or child
  locations still reference the location, with a clear message explaining what
  to do first.
- **Compact Add Book preview:** found metadata now appears as a compact cover,
  title, author, source/ISBN, conflict-field count, and imprint row; the full
  description stays in the editable field, and conflict/disclosure labels show
  the number of fields to review. Title-search descriptions clamp to two lines.
- **Add-on README:** the logo uses an absolute raw GitHub URL so it renders in
  Home Assistant's add-on view.

### Upgrade notes

- No database schema migrations or add-on option changes are included in
  1.0.1; existing data in `/data/bibliomia.db` is preserved.
- Back up `/data/bibliomia.db` (and any WAL/SHM files) before updating as a
  good practice.
- After updating, confirm the header menu shows **Bibliomia v1.0.1** and
  `GET /health` reports `"version": "1.0.1"`. If the Home Assistant app still
  shows an older cached layout, clear the app cache or open Bibliomia in a
  normal browser once and reopen the sidebar panel.
- The optional guest port remains LAN-only; do not expose it to the public
  internet.

## 1.0.0

Released: 2026-12-29

Bibliomia 1.0.0 is the first stable Home Assistant add-on release. It is a
self-hosted household library catalog and lending app that runs inside Home
Assistant, keeps its SQLite database in `/data/bibliomia.db`, and makes no
analytics or telemetry requests.

## Highlights

- **Home Assistant add-on:** install from the repository URL, open Bibliomia in
  the sidebar through ingress, and let Home Assistant backups include the
  library database. Multi-arch images are published for `linux/amd64` and
  `linux/arm64`.
- **Cataloging and metadata:** scan or enter an ISBN, search by title/author, or
  enter books manually without an ISBN. Metadata comes from Hardcover (optional
  primary), Google Books, Open Library, Library of Congress,
  Wikidata/Wikipedia, and OpenAlex.
- **Conflict review and covers:** review provider disagreements per field, pick
  alternatives or **Don't include** / **None (keep current)** for every field
  (including title and authors), and choose the cover matching the physical
  copy.
- **Title/author metadata lookup for no-ISBN books:** use **Find metadata using
  title & author** while adding a manual book, or **Refresh metadata** on a book
  without an ISBN.
- **Copies, locations, owners, and lending:** track multiple copies, shelves,
  inventory codes, owners, borrowers, due dates, checkout/return, copy history,
  and admin-only **Active loans**.
- **Owner setup:** Home Assistant `person.*` accounts are discovered as owner
  options (optionally filtered by `owner_persons`), configurable default for
  `default_owner_name`, fallback `household_members`, and an admin **Owner
  settings** sheet.
- **Guest circulation:** optionally map port `8000/tcp` for LAN-only guest
  access (`guest_access: checkout_only` by default) so guests can browse,
  search, scan or enter ISBNs, check out, and return books without a Home
  Assistant login.
- **UI:** flat Pine & Brass dark/light interface, mobile-first Library with
  grid/list views and density options, title/author/genre browsing, book detail
  sheets, and current README screenshots.

## Scanning and local OCR fallback

- Live camera scanning is used on HTTPS and photo barcode scanning on plain
  HTTP.
- When a scanned barcode is not an ISBN, Bibliomia shows immediate status,
  pauses live scanning if needed, and uses a lazy-loaded local Tesseract.js OCR
  fallback to read printed ISBN-10/ISBN-13 candidates from the full image or
  barcode-band crops.
- A single valid ISBN resolves automatically; multiple candidates appear as
  choices; no result or a timeout shows an actionable error and focuses manual
  ISBN entry (or resumes live scanning with throttled retries).
- OCR assets are vendored with the add-on and only loaded when needed. Scanning
  and OCR make no external network requests.
- Scan diagnostics show camera/decoder support, decoder and OCR attempts,
  timings, raw OCR text, candidates, ignored/rejected barcodes, and errors.

## Upgrade notes

- Back up `/data/bibliomia.db` (and any `bibliomia.db-wal` / `bibliomia.db-shm`
  files if present) before updating. For a manual copy, stop the add-on first.
- Schema migrations run automatically on start. Existing databases from earlier
  versions upgrade in place without losing books, copies, borrowers, loans,
  locations, or saved owner settings.
- Add-on options remain compatible:
  `default_owner_name`, `owner_persons`, `household_members`,
  `google_books_api_key`, `hardcover_api_token`,
  `metadata_timeout_seconds`, and `guest_access`.
- After updating, confirm the header menu shows **Bibliomia v1.0.0**;
  `GET /health` also reports `"version": "1.0.0"`. If the Home Assistant app
  shows an old cached layout, clear the app cache or open Bibliomia in a normal
  browser once and reopen the sidebar panel.
- The optional guest port stays LAN-only; do not expose it to the public
  internet.

## Documentation

- [README](../README.md) — install, configuration, usage, backups, and
  troubleshooting.
- [Add-on docs](../bibliomia-addon/DOCS.md) — add-on setup, options, library UI,
  circulation, guest access, scanning/OCR, and upgrades.
- [Development guide](DEVELOPMENT.md) and [product spec](SPEC.md) — local
  development, API, migrations, release process, and roadmap.
- [Changelog](../bibliomia-addon/CHANGELOG.md) — details for 1.0.0 and earlier
  releases.
