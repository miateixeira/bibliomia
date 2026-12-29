# Bibliomia Home Assistant add-on

Bibliomia runs inside Home Assistant OS as an add-on. The full UI is available
in the Home Assistant sidebar through ingress. The app opens on a single
Library screen with Scan and Book detail sheets, plus admin-only Add book,
Manage locations, active loans, manage copies, owner settings, and genre
cleanup actions.

## Install

Home Assistant calls add-ons **apps** from version 2026.2 onward; the terms are
used interchangeably below.

Add this repository directly from your Home Assistant instance:

[![Open your Home Assistant instance and show the add app repository dialog with a specific repository URL pre-filled.](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2Fmiateixeira%2Fbibliomia)

Or add it manually:

1. In Home Assistant, open **Settings → Apps → Install app** (older versions:
   **Settings → Add-ons → Add-on Store**), open **⋮ → Repositories**, and add
   `https://github.com/miateixeira/bibliomia`.
2. Install **Bibliomia**.
3. Configure options if needed and start the app.
4. Open **Bibliomia** from the sidebar.

Data is stored at `/data/bibliomia.db` inside the app and is included in Home
Assistant backups.

## Options

- `default_owner_name`: optional owner preselected in the Add book owner
  dropdown. It must match one of the available owner options; blank or unmatched
  values show the neutral “Select an owner” prompt.
- `owner_persons`: optional default filter for Home Assistant `person.*`
  accounts to show as owner options. List entity IDs or friendly names, e.g.
  `["person.alex", "person.sam"]` or `["Alex", "Sam"]`. Leave empty to include
  all discovered HA persons. Admins can also choose people with checkboxes in
  the in-app **Owner settings** sheet; a saved selection overrides this option
  until reset to defaults.
- `household_members`: optional fallback/additional owner names. Bibliomia
  discovers Home Assistant `person.*` accounts automatically and uses those
  names as the primary owner options; add names here for people without a
  `person.*` entity or when HA discovery is unavailable, e.g.
  `["Alex", "Sam"]`. Leave empty to use HA persons only.
- `google_books_api_key`: Google Books API key used for metadata lookups
  (second priority after Hardcover when configured). Recommended so lookups do
  not hit the anonymous daily quota.
- `hardcover_api_token`: optional Hardcover personal API token. When set,
  Hardcover is the primary metadata provider ahead of Google Books. Create one
  at `https://hardcover.app/account/api` with read-only catalog scopes
  (`read:catalog`) when possible.
- `metadata_timeout_seconds`: metadata lookup timeout in seconds (1–30,
  default `5`).
- `guest_access`: `checkout_only` (recommended default) or `full`. Applies to
  direct (non-ingress) access when a guest port is exposed.

## Library UI

The Library is the home screen for everyone:

- **Search and filters:** search by title, subtitle, series, publisher, author,
  genre, and ISBN. Filters cover location, availability, owner, and genre; sort by
  Title, Author (by surname), Series (by position), Recently added, or Recent
  activity. Active filters appear as removable chips.
- **Browse modes:** switch between **Title** (default), **Authors**, and
  **Genres**, with counts and in-mode search. Selecting an author or genre
  returns to Title mode filtered to that value.
- **Views:** switch between Grid and List views with Compact, Comfortable, and
  Expanded density levels. Choices are remembered per browser.
- **Book cards:** show cover, series name/position above the title, title,
  author, and year. Tapping a book opens the detail sheet with stored metadata,
  copies, availability, checkout/return actions, and copy history.
- **Summary and version:** the header shows the library summary, and the header
  menu shows the running version (`Bibliomia vX.Y.Z`).

The app header and the Library search/filter/sort controls stay sticky while
scrolling, and active-filter chips let you clear individual filters.

## Adding and editing books

Admins can open **Add book** from the header menu.

- Scan or type an ISBN, or use **Search by title or author** when an ISBN has
  no provider match.
- When a scanned barcode is not an ISBN, Bibliomia uses local OCR to read the
  printed ISBN from the image. One valid ISBN resolves automatically; multiple
  candidates appear as choices and fill the manual ISBN field; no result or a
  timeout shows an error and focuses manual entry.
- Use **Enter book manually (no ISBN)** for older or non-ISBN books, then
  **Find metadata using title & author** to preview and apply provider metadata.
- Review provider disagreements in **Review metadata conflicts**; alternatives
  are shown as readable cards with the value first and source label below. For
  each field (including Title and Authors), choose a provider value or
  **Don't include** / **None (keep current)**.
- Choose a cover when providers return different cover images.
- Provider genres are mapped to a curated canonical vocabulary; custom genres
  are allowed, with suggestions in the genre field.
- Every copy requires an owner and location. You can add a new location inline
  with **＋ Create new location…** from the location dropdown.
- Existing ISBNs show existing copies; a matching title/author under a
  different ISBN shows a duplicate warning.
- Metadata comes primarily from Hardcover (when configured) or Google Books,
  with Open Library, Library of Congress, Wikidata/Wikipedia, and OpenAlex as
  fallbacks. Descriptions are scored/cleaned and kept in full, publication
  dates are stored as a 4-digit year, and series metadata uses Hardcover →
  Open Library → parsed subtitle priority.
- In the book detail sheet, admins can edit book details, preview/apply
  refreshed provider metadata (books without an ISBN refresh by title and
  author), move a copy to another location, or remove a copy. During refresh,
  **None (keep current)** keeps the existing value for any conflicting field,
  including title and authors. Each copy has a **History** action showing its
  loan timeline.

## Circulation and admin actions

- **Checkout/return:** open **Scan book**, scan or enter an ISBN, then open the
  book detail sheet to check out or return a copy. Checkout supports an optional
  due date and borrower identity matching by contact or unique name.
- **Active loans (admins):** the header menu's **Active loans** view lists
  outstanding loans with borrower, book/copy, due date, and overdue status, and
  allows returning a copy from the list.
- **Manage copies (admins):** bulk move or remove copies. Checked-out copies
  can be moved but not removed until returned. Removing a book's last copy
  deletes the book record; removed copies lose their loan history.
- **Manage locations (admins):** create, edit, activate/deactivate, or
  permanently delete unused shelf locations. Locations with assigned copies
  must have their copies moved or removed first.
- **Clean genres (admins):** re-normalize existing stored genre labels.
- **Owner settings (admins):** choose which discovered Home Assistant
  `person.*` accounts appear as owner options using checkboxes, or reset to
  configuration defaults.

## Guest access (home Wi-Fi, no HA login)

Home Assistant does not provide guest accounts for add-ons. To let guests
browse and circulate books:

1. In the add-on **Configuration**, map host port `8000/tcp` to a host port
   (e.g. `8000`). This exposes the service on your HA LAN IP only on your
   local network.
2. Keep `guest_access` set to `checkout_only` (recommended).
3. Print a QR code pointing to `http://<YOUR-HA-LAN-IP>:<PORT>/` (example:
   `http://192.168.1.50:8000/`). The legacy `/browse`, `/checkout`, and
   `/return` paths also open the Library.
4. Guests scan the QR on their own phone, browse/filter, view book details,
   scan or manually enter an ISBN, check out, and return books.

In `checkout_only` mode, adding books, editing metadata, managing locations,
removing copies, and the admin Active loans view are hidden and blocked.
Direct guest access is limited to browse/search/filter, metadata resolution,
book details, and checkout/return endpoints. Keep the guest port LAN-only and
never expose it publicly.

## Camera scanning and OCR fallback

The scan button uses live camera on HTTPS and falls back to photo capture on
plain HTTP (no HTTPS required). Photos are downscaled once and decoded directly
from canvas pixels with native BarcodeDetector or vendored zxing-wasm, then
prioritized stretched/binarized/ROI variants with a 5-second budget. Live
scanning prefers EAN-13 ISBN barcodes and ignores short non-ISBN add-on
barcodes (such as a 5-digit price code next to an ISBN), keeping the scanner
running until it reads the ISBN.

When a scanned barcode is a non-ISBN EAN (for example a publisher or inventory
barcode), the Scan sheet immediately shows that it is looking for a printed
ISBN in the image. Bibliomia then runs local OCR on the full image and
barcode-band crops, validates ISBN-10/ISBN-13 candidates (including checksum
and common OCR character confusion), and either resolves a single valid ISBN,
offers multiple candidates as choices, or asks you to enter the ISBN manually.
With live camera scanning, the current frame is captured, scanning pauses for
OCR, and scanning resumes after a failure or timeout (repeated retries for the
same barcode are throttled). On the photo flow, a failure or timeout focuses
the manual ISBN field.

The OCR assets (Tesseract.js, SIMD-LSTM WASM core, and English traineddata)
are vendored with the add-on and loaded only when needed; scanning and OCR
make no external network requests. Scan errors and hints appear inside the
Scan book sheet. Open **Scan diagnostics** to see camera support, decoder
attempts and timings, OCR availability, OCR attempts/timings/raw text/
candidates/errors, ignored/rejected barcodes, last error/value, and copy
details for troubleshooting. Manual entry is always available.

## Backups and updates

- **Backups:** `/data/bibliomia.db` is included in Home Assistant backups. For
  manual backup/restore, stop the add-on first and copy/replace the database
  (including any `-wal`/`-shm` files if present).
- **Updates:** update the add-on from the store; migrations run automatically on
  start.

### If the UI still looks old after updating

The add-on store version can be current while the Home Assistant app's WebView
keeps serving an old cached page.

1. Open the Bibliomia sidebar panel and header menu. If it shows an older
   `Bibliomia vX.Y.Z`, update/reinstall the add-on and restart it. The same
   version is in `GET /health`, `GET /v1/access`, and the startup log.
2. If it shows the current version but the old layout remains, clear the HA app
   cache or open the panel in a normal browser once, then reopen the sidebar
   panel. Responses use no-store cache headers and versioned asset URLs.

## Migration from the old standalone deployment

1. Stop the old service.
2. Copy the SQLite database into the add-on data folder as `/data/bibliomia.db`.
   If WAL files exist (`bibliomia.db-wal`, `bibliomia.db-shm`), copy them too
   (best: copy while stopped so WAL is checkpointed).
3. Start the add-on. Migrations run automatically on start.

## Notes

- The add-on is intended for trusted home-LAN use.
- Direct guest access is limited by `guest_access` and should only be exposed on
  your home network.
