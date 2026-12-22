# Bibliomia Home Assistant add-on

Bibliomia runs inside Home Assistant OS as an add-on. The full UI is available in the HA sidebar (ingress). The app opens on a single Library screen (no tabs), with Scan and Book detail sheets and admin-only Add book / Manage locations pages.

## Install

1. Add this repository to Home Assistant: **Settings → Add-ons → Add-on Store → ⋮ → Repositories** and add the repo URL.
2. Install **Bibliomia**.
3. Start the add-on and open **Bibliomia** from the sidebar.

Data is stored in `/data/bibliomia.db` inside the add-on and is included in Home Assistant backups.

## Options

- `default_owner_name`: owner preselected in the Add book owner dropdown (default `Mia`).
- `household_members`: fallback owner list for the required Add book dropdown and Library owner filter (default `["Mia"]`). The add-on also reads Home Assistant `person.*` entities through the Supervisor API and merges them in; add names here if a household member has no person entity, e.g. `["Mia", "Alex"]`.
- `google_books_api_key`: Google Books API key used for metadata lookups (second priority after Hardcover when configured). Recommended so lookups don’t hit the anonymous daily quota.
- `hardcover_api_token`: optional Hardcover personal API token. When set, Hardcover is the primary metadata provider (ahead of Google Books). Create one at `https://hardcover.app/account/api` with read-only catalog scopes (`read:catalog`) when possible.
- `metadata_timeout_seconds`: metadata lookup timeout.
- `guest_access`: `checkout_only` (recommended) or `full`. Applies to direct (non-ingress) access when a guest port is exposed.

## Guest access (home Wi-Fi, no HA login)

Non-household guests can't use the HA app/panel (HA has no guest mode). To let guests browse, check out, and return books:

1. In the add-on **Configuration**, set a host port mapping for `8000/tcp` (e.g. `8000`). This exposes the service on your HA LAN IP only on your network.
2. Keep `guest_access` set to `checkout_only` (recommended). This limits direct access to browse/search/filter, book details, checkout, and return plus the API endpoints those flows need; add-book and location management remain HA-only (admin).
3. Print a QR code that points to: `http://<YOUR-HA-LAN-IP>:<PORT>/` (example: `http://192.168.1.50:8000/`). The legacy `/browse`, `/checkout`, and `/return` paths also open the Library.
4. Guests scan the QR on their own phone, can filter by location/availability/owner, and use **manual ISBN entry** when scanning is unavailable.

**UI note:** the Library summary shows the total number of books in the library. Clicking a book opens a detail sheet with stored metadata, copies, availability, and checkout/return actions. Admins can edit book details, preview/apply refreshed provider metadata, move a copy to a different location, or remove a copy from this sheet. The header menu’s **Manage copies** sheet supports selecting copies to bulk move or remove (checked-out copies are skipped on removal; removing a book’s last copy deletes the book record, and removed copies lose their loan history). Each copy also has a **History** action showing its loan timeline; removing a checked-out copy is blocked, and removing the last copy also deletes the book record. Scanning or entering an ISBN that already exists shows the existing copies; a matching title/author under another ISBN shows a duplicate warning. Owners are selected from `household_members` when adding a book and can be used as a Library filter. When providers return conflicting metadata, Add Book and Refresh metadata show a **Review metadata conflicts** section with provider-labeled alternatives shown as readable cards (value first, source label below) so long values remain legible on mobile. When adding a copy, admins can use **Search by title or author** when an ISBN has no provider match, use **Enter book manually (no ISBN)** for books without ISBNs, and can choose **＋ Create new location…** in the location dropdown to add and select a new location inline. When providers return different cover images, Add Book and Refresh metadata show a cover picker so you can match the physical copy. Metadata and descriptive summaries (up to about 5 sentences) are sourced primarily from Hardcover (when configured) or Google Books, with Open Library, Library of Congress, Wikidata/Wikipedia, and OpenAlex fallbacks; provider descriptions are scored and review/commentary/marketing text is rejected in favor of summary-like text, which is kept in full with Unicode diacritics normalized; publication dates are stored as the 4-digit year only; genres are populated from Google Books categories and filtered Open Library subjects against a curated canonical vocabulary, can be edited when adding a book (custom genres are allowed), and can be used to search and filter the Library, which also supports filtering by series and sorting by Title, Author (by surname), Series (by position), Recently added, or Recent activity. Series metadata uses Hardcover → Open Library → parsed subtitle priority (series-like subtitles such as “Book One of …” are moved into series fields); series name/position appears above card titles, and tapping a series or author in the detail sheet filters the Library. Admins can run **Clean genres** in the header menu to normalize existing stored genres. The Library supports Grid/List views with Compact, Comfortable, and Expanded density levels, plus Title/Authors/Genres browse modes; the search/filter/control panel is sticky and active filters have clearable chips. Open the header menu to see the running version (`Bibliomia vX.Y.Z`).

**Camera scanning note:** the scan button uses live camera on HTTPS and falls back to photo-capture on plain HTTP (no HTTPS required). Photos are downscaled once and decoded directly from canvas pixels with native BarcodeDetector or vendored zxing-wasm, then prioritized stretched/binarized/ROI variants with a 5-second budget. Live scanning prefers EAN-13 ISBN barcodes and ignores short non-ISBN add-on barcodes (such as the 5-digit price code next to an ISBN), keeping the scanner running until it reads the ISBN. Scan errors and hints appear inside the Scan book sheet. Open **Scan diagnostics** in the scan sheet to see camera support, per-attempt timings, ignored/rejected barcodes, last error/value, and copy the details for troubleshooting. Manual entry is always available.

## If the UI still looks old after updating

The add-on store version can be current while the Home Assistant app's WebView keeps serving an old cached `index.html`.

1. Open the Bibliomia sidebar panel and the header menu. If it shows an older `Bibliomia vX.Y.Z`, update/reinstall the add-on and restart it. The same version is in `GET /health`, `GET /v1/access`, and the add-on startup log.
2. If it shows the current version but the old tabbed layout remains, clear the HA app cache or open the panel in a normal browser once, then reopen the sidebar panel. From 0.1.8 onward, all responses use no-store cache headers and asset URLs are tied to the running version, so this should not recur.

## Migration from the old standalone deployment

If you used the previous separate-VM/Docker deployment:

1. Stop the old service.
2. Copy the SQLite database into the add-on data folder as `/data/bibliomia.db`. If WAL files exist (`bibliomia.db-wal`, `bibliomia.db-shm`), copy them too (best: copy while stopped so WAL is checkpointed).
3. Start the add-on. Migrations run automatically on start.

## Notes

- The add-on is intended for trusted home-LAN use.
- Direct guest access is limited by `guest_access` and should only be exposed on your home network.
