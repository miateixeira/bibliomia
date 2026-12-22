# Bibliomia

Bibliomia is a self-hosted system for cataloging and lending a household's physical books. It runs as a **Home Assistant OS add-on** (recommended): Bibliomia owns library records and circulation rules, and Home Assistant provides the sidebar app/panel, access control, and backups.

## Goals

- Scan/enter ISBN barcodes to inventory physical books.
- Fetch and edit book metadata automatically.
- Track individual copies, shelf locations, availability, and full loan history.
- Offer mobile-friendly add, checkout, return, browse, and search flows.
- Run inside Home Assistant (HAOS) with no separate website to manage.
- Keep household lending data local by default.

## How it runs (HAOS add-on, recommended)

```text
Household (HA app / local HA URL)
  -> HA sidebar panel "Bibliomia" (ingress, HA-authenticated)
       -> Bibliomia add-on (FastAPI + web UI + /v1 API)
            -> SQLite DB at /data/bibliomia.db (included in HA backups)

Guest (own phone, home Wi-Fi, scans printed QR)
  -> http://<HA-LAN-IP>:<guest-port>/  (LAN-only, no HA login)
       -> same add-on, same DB (guest browse/filter/checkout/return only)
```

- **Household:** open the *Bibliomia* sidebar panel in Home Assistant (works in the HA app or local HA URL). The app opens on a single **Library** screen: search/filter, tap a book for details, and use the **Scan book** sheet for checkout/return. Add book and Manage locations live in the header menu. Dark mode is supported (defaults to dark, can follow the HA theme when opened in the HA sidebar, and can be toggled per-browser).
- **Guests (non-household):** a printed QR can point to a guest checkout/return URL on your LAN (optional). Guests do **not** use the HA app and do not need an HA account. See “Guest checkout”.
- **Data/backups:** the DB lives in the add-on `/data` volume and is included in Home Assistant backups.

> The old separate-VM + Docker Compose + Caddy/public-URL deployment is still in `deploy/` as a **legacy/optional** path, but it is not the default.

## Web UI

There are no top-level tabs. The **Library** is the home screen for everyone:

- **Search** matches title, subtitle, publisher, author, genre, and ISBN.
- **Filters** cover **location**, **availability**, **owner**, **genre**, and **series** (only genres/series present in the library are shown); **Sort by** offers Title, Author (by surname), Series (by position), Recently added, and Recent activity. Owner choices come from the configured household members.
- Library cards show only the cover, title, author, and year; tapping a book opens a detail sheet with all stored metadata, copies, availability, and checkout/return actions. Each copy has a **History** action showing its loan timeline. Admins can also edit book details, refresh metadata from providers, move a copy to a different location, or remove a copy from the sheet.
- **Scan book** opens a sheet that combines live camera scanning (HTTPS), photo-capture scanning (plain HTTP), and manual ISBN entry. Checkout and return are handled from the resolved book's detail sheet, not separate pages.
- The header summary shows the **total number of books in the library** in place of the old available/checked-out counts. The Library supports Grid/List views with three density levels each, remembered per browser, plus Library/Authors/Genres browse modes. The search/filter/control panel is sticky, and every active filter has a clearable chip.
- Admin-only pages/actions: **Add book** (full page with a required owner dropdown), **Manage locations** (header menu), copy **Move/Remove** actions in the book detail sheet, and **Manage copies** (header menu) for bulk moving/removing selected copies. Guests never see these controls, and the API enforces the same boundary.
- Removing a copy is blocked while it is checked out. If the removed copy was the last copy of a book, the book record is removed too.
- Open the header menu to see the running version (`Bibliomia vX.Y.Z`). Pages and static assets are served with no-store cache headers and versioned asset URLs, so HA's app/browser should not keep an old UI after an update.

### If the UI looks old after updating

The add-on store showing a new version does not guarantee the HA app's WebView has fetched the new page. Check the version in Bibliomia's header menu:

- If it shows an older version, reload the repository in HA, reinstall/update the add-on, and restart it. The running version is also returned by `GET /health` and `GET /v1/access` and logged at startup.
- If it shows the current version but the layout is old, the WebView is using a cached page from before no-store headers were added. Clear the HA app cache (or open the panel in a normal browser once) and reopen the sidebar panel.

## Guest checkout (QR, home Wi‑Fi)

HA does not provide guest access to add-ons, so guests use a small LAN-exposed checkout/return page served by the same add-on:

1. In the add-on configuration, map a host port for `8000/tcp` (e.g. `8000`) and keep `guest_access` = `checkout_only` (recommended).
2. Print a QR code pointing to `http://<YOUR-HA-LAN-IP>:<PORT>/` (example `http://192.168.1.50:8000/`). The legacy `/checkout`, `/return`, and `/browse` paths still open the same Library screen.
3. Guests can browse/search/filter (including by owner and location), view book details, scan/enter an ISBN, check out, and return. Adding books and managing locations are hidden and blocked for guests.

**Camera note:** the scan button uses live camera streaming when Home Assistant is accessed in a secure context (HTTPS, e.g. Nabu Casa). On plain HTTP it automatically falls back to taking a photo and decoding the barcode locally (no HTTPS needed). Photos are downscaled once and decoded directly from canvas data using the browser native BarcodeDetector (when available) or vendored zxing-wasm, then prioritized color-normalized, binarized, and barcode-band ROI variants within a 5-second budget. Live scanning prefers EAN-13 ISBN barcodes and ignores short non-ISBN add-on barcodes such as the 5-digit price barcode next to an ISBN, keeping the camera running until it reads the ISBN. The scan sheet’s **Scan diagnostics** section shows camera support, per-attempt timings, ignored/rejected barcodes, and the last error/value. Manual entry is always available.

With `guest_access=checkout_only` (default/recommended), direct (non-ingress) access is limited to browse + checkout/return and the API endpoints those flows need; adding copies and managing locations remain HA-only (admin).

## Core model

The key design choice is to distinguish bibliographic metadata from owned objects:

- **Book:** shared edition-level metadata, including title, authors, genres/subjects, series name/position, publisher, cover, and identifiers.
- **Copy:** one physical object owned by the household. It has a location, a required owner chosen from the configured household members, an optional internal inventory code, and lending state.
- **Location:** a hierarchical physical place, such as `Living room / Bookcase A / Shelf 3`.
- **Borrower:** a household member identified by display name plus a phone or email (at least one required) so contacts deduplicate reliably.
- **Loan:** one checkout of a single copy, retained after return as history.

```text
books 1 --- * book_identifiers
books 1 --- * copies
locations 1 --- * copies
borrowers 1 --- * loans
copies 1 --- * loans
metadata_fetches * --- 1 books
```

**Edition vs. work.** `Book` currently means edition-level metadata: every distinct ISBN (edition/format) gets its own record. Two copies of the *same* edition share one `Book`; two *different* editions of a title are two `Book`s. A later **Work** abstraction may group editions of the same intellectual work (heuristically matched by title + author across ISBNs) so browse/search can show works with their edition variants beneath. Intended as an additive schema change; nothing in the current cataloging plan prevents it.

## V1 scope

The first implementation slice focuses on cataloging, not circulation or Home Assistant integration. It should prove that Bibliomia can validate an ISBN, preview metadata, create a book, create a physical copy, assign it to a location, and list the catalog.

V1 includes:

- FastAPI project setup managed with `uv`.
- SQLite, SQLAlchemy, and Alembic.
- ISBN normalization and validation, canonicalizing valid ISBN-10 values to ISBN-13 for matching.
- Metadata preview from Hardcover (primary when configured) then Google Books, with Open Library, Library of Congress, Wikidata/Wikipedia, and OpenAlex fallback and field filling; multiple provider covers are offered as a picker so you can choose the one matching your physical copy; provider descriptions are scored so review/commentary/marketing text is rejected, the chosen summary-like description is kept in full (no fixed sentence/character truncation), and Unicode diacritics are normalized/preserved.
- `books`, `book_identifiers`, `locations`, and `copies`.
- A development seed location named `Test Location`.
- `copies.owner_name` is required and selected from the configured household members; it is also a Library filter.

V1 excludes, but keeps room for:

- borrowers and loans (delivered in phase 4);
- checkout and return flows;
- Home Assistant REST sensors and dashboards;
- subject, genre, and advanced browsing metadata;
- copy condition tracking.

### Initial schema

| Table | Purpose | Key fields |
| --- | --- | --- |
| `books` | Bibliographic record | `id`, `title`, `subtitle`, `authors_json`, `description`, `publisher`, `published_date` (4-digit year), `cover_url`, `metadata_source`, timestamps |
| `book_identifiers` | ISBNs and future identifiers | `id`, `book_id`, `scheme`, `value`, `normalized_value`, `is_primary` |
| `locations` | Shelf hierarchy | `id`, `name`, `parent_id`, `code`, `notes`, `sort_order`, `active` |
| `copies` | Individually owned books | `id`, `book_id`, `owner_name`, `inventory_code`, `location_id`, `status`, `notes`, timestamps |
| `borrowers` | Borrower identity and contacts | `id`, `display_name`, `phone`, `email`, `notes`, `active`, timestamps |
| `loans` | Checkout and return history | `id`, `copy_id`, `borrower_id`, `checked_out_at`, `due_at`, `returned_at`, checkout/return notes |
| `metadata_fetches` | Lookup diagnostics/cache, later phase | `id`, `book_id`, `provider`, `identifier`, `fetched_at`, `success`, response/error summary |

Constraints and indexes:

- Make `book_identifiers (scheme, normalized_value)` unique. Normalize ISBN formatting and convert valid ISBN-10 values to ISBN-13 for canonical matching.
- Make `copies.inventory_code` unique when present. It supports future internal labels separate from publisher ISBNs.
- Make `borrowers.email` and `borrowers.phone` unique when present (partial unique indexes), so a household member is represented by one record and dedupe-by-contact stays reliable.
- Make `locations.code` unique; use it for stable location references, labels, and return guidance.
- Enforce at most one active loan per copy with a partial unique index on `loans(copy_id) WHERE returned_at IS NULL`.
- Use copy statuses `available`, `checked_out`, `lost`, `retired`, and `maintenance`. Before circulation exists, V1 should normally create copies as `available`. Once loans exist, the active-loan constraint remains the authoritative circulation guard.
- Index copy location, borrower ID, active-loan dates, title search fields, and normalized identifiers.

The first version intentionally stores authors as JSON. Add normalized author, genre, or subject tables later only if advanced browsing requires them.

## ISBN and metadata workflow

1. The scanner/manual entry sends a raw barcode to `POST /v1/books/resolve`.
2. The API normalizes and validates ISBN-10/ISBN-13 checksums, then searches local records first.
3. For an unknown ISBN, the metadata service queries Hardcover, Google Books, Open Library, Library of Congress, Wikidata/Wikipedia, and OpenAlex in parallel.
4. Hardcover (when configured) is preferred for core metadata and descriptions, then Google Books; lower-priority providers fill missing fields or serve as fallbacks when earlier providers are unavailable.
5. The API returns normalized metadata, source provenance, and warnings for review.
6. The user confirms or edits it, selects a location, and creates a physical copy.

Provider data is an editable starting point, not permanent truth. Store provenance and diagnostic fetch outcomes so bad or incomplete imports can be understood and corrected.

**Barcodes are not always ISBNs.** `resolve` classifies raw scans by length and checksum before treating them as identifiers: Bookland EAN-13 (`978`/`979` prefix) is the ISBN-13; ISBN-10s are canonicalized to ISBN-13; UPC-A, EAN-8, and non-book EAN-13 barcodes are recognized but carry no ISBN, so the API returns a `kind` plus actionable guidance ("enter the ISBN printed above the barcode") rather than an error. Recorded decision: no provider lookup is attempted on raw non-ISBN codes (retailer-allocated UPCs rarely resolve); revisit only if demand appears.

## API

All JSON endpoints are versioned under `/v1`; the web UI is served at `/` (and under the HA ingress prefix when running as an add-on). FastAPI's OpenAPI documentation is exposed at `/docs` only to trusted local administrators.

| Area | Endpoint examples | Role |
| --- | --- | --- |
| Health | `GET /health` | Readiness/liveness monitoring |
| Access | `GET /v1/access` | Capabilities and household member list for the current UI role |
| Metadata | `POST /v1/books/resolve` | ISBN validation and metadata preview |
| Books | `GET /v1/books`, `GET/PATCH /v1/books/{id}` | Browse, search, inspect, edit |
| Copies | `POST /v1/copies`, `GET/PATCH /v1/copies/{id}` | Catalog, move, retire, inspect |
| Locations | `GET/POST /v1/locations`, `PATCH /v1/locations/{id}` | Manage shelves |
| Borrowers | `GET/POST /v1/borrowers`, `PATCH /v1/borrowers/{id}` | Manage household borrowers |
| Loans | `POST /v1/loans`, `POST /v1/loans/{id}/return`, `GET /v1/loans` | Circulation and history |
| Dashboard | `GET /v1/summary`, `GET /v1/loans/active` | Compact Home Assistant data |

A checkout request should be transactional: reject an already-loaned copy, resolve/create the borrower according to a documented matching rule, create the loan, and update the copy state atomically.

**Borrower matching policy (recorded).** A borrower must provide a phone number or an email (`borrowers.phone`/`borrowers.email`, at least one required, normalized on write). Checkout resolves the borrower in order: explicit contact match (email, then phone) → exact case-insensitive display-name match if it is unique → otherwise create a new borrower, which still requires contact. A name matching several active borrowers is rejected with a 409 asking for a phone or email, so a household member is never split into duplicates or silently merged into the wrong person.

## Mobile checkout and return workflow

The web interface is mobile-first and uses browser-camera scanning when available (initially with `html5-qrcode`), with manual ISBN entry as a fallback.

- **Add book:** scan/enter → review/edit metadata (with a **Review metadata conflicts** section when providers disagree; or **Search by title or author** if the ISBN lookup has no match, or **Enter book manually (no ISBN)** for old/non-ISBN books) → select a required owner and location (or create a new location inline from the dropdown) → save. Provider genres are mapped to a curated canonical vocabulary; custom genres remain supported, with suggestions in the genre field. The header menu’s admin **Clean genres** action re-normalizes existing books. Existing ISBNs show existing copies; new ISBNs warn about possible duplicates with the same title/author.
- **Checkout:** Scan book → scan/enter ISBN → open the book detail sheet → choose Check out → enter borrower → confirm.
- **Return:** Scan book → scan/enter ISBN → open the book detail sheet → choose Return → confirm → see the copy's stored location so you know where to reshelve it.
- **Duplicates:** an ISBN scan must show all matching available copies with their location and inventory code.

The printed guest QR (optional) points to `http://<HA-LAN-IP>:<guest-port>/` and is for LAN browse/checkout/return only. It never carries an API credential or administrator authority. Shelf locations are stored on each copy for browsing, inventory, filtering, and return instructions.

## Security

- **Household (recommended):** access the full app through the Home Assistant ingress panel (HA authentication). No separate public website is required.
- **Guest checkout (optional):** expose a LAN port and keep `BIBLIOMIA_GUEST_ACCESS=checkout_only` so direct access is limited to browse/search/filter, book details, checkout, and return. Do not expose the guest port publicly.
- **Legacy standalone mode (`deploy/`):** can be run behind Caddy/HTTPS with its own auth model; see `deploy/README.md`. That path is optional/legacy.

Rate-limit/validate inputs as needed for your exposure model. Do not expose the service publicly unless it is behind a deliberate VPN or secure reverse proxy.

## Home Assistant integration

The primary integration is the **HAOS add-on + ingress sidebar panel** (this repo’s `bibliomia-addon/` and `repository.yaml`).

Future/optional native integration (not required for the in-HA app):
- REST/sensor polling of `GET /v1/summary`, `GET /v1/loans/active`, `GET /health`.
- A custom component exposing services for checkout/return/resolve on top of the same `/v1` API.

The custom integration should call the HTTP API and never SQLite directly.

## Deployment

### Recommended: Home Assistant OS add-on

- Add this repo as an add-on repository in Home Assistant.
- Install/start the **Bibliomia** add-on; open it from the sidebar.
- DB: `/data/bibliomia.db` (add-on persistent storage, included in HA backups).
- Image is built by this repo (`.github/workflows/publish-image.yml`) and published to GHCR for the add-on.

See `bibliomia-addon/DOCS.md` for add-on options, guest QR setup, and migration.

### Legacy/optional: standalone Docker VM

The previous Docker Compose + Caddy + Cloudflare/DNS deployment remains in `deploy/` for reference/guest-HTTPS use cases. It is **not** the default. See `deploy/README.md`.

## Planned layout

```text
app/
  api/              # route modules and request/response schemas
  core/             # settings, auth, logging, ISBN utilities
  db/               # SQLAlchemy models, session, Alembic migrations
  services/         # metadata adapters, cataloging, circulation
  web/              # scanner/browse pages and static assets
bibliomia-addon/    # Home Assistant add-on packaging (ingress panel)
repository.yaml     # HA add-on repository metadata
tests/
  api/
  services/
  integration/
deploy/              # legacy/optional standalone Docker + Caddy deployment
docs/
  decisions/        # architecture decision records
```

## Local development

V1 uses `uv` for Python dependency management. After installing `uv`, set up the project with:

```sh
uv sync --extra dev
```

If your network blocks PyPI, rerun the command with an explicit package index, for example:

```sh
UV_CACHE_DIR=.uv-cache uv sync --extra dev --default-index https://pypi.org/simple
```

Run the development server from the project root:

```sh
UV_CACHE_DIR=.uv-cache uv run uvicorn app.main:app --reload
```

Create the initial schema with Alembic:

```sh
UV_CACHE_DIR=.uv-cache uv run alembic upgrade head
```

Create the V1 development seed location:

```sh
UV_CACHE_DIR=.uv-cache uv run bibliomia seed-dev
```

Useful local URLs:

- `http://127.0.0.1:8000/` for the Library (search/filter, book details, scan/checkout/return).
- `http://127.0.0.1:8000/add` for the admin add-book page.
- `http://127.0.0.1:8000/locations` for admin location management.
- `http://127.0.0.1:8000/checkout`, `/return`, and `/browse` are legacy paths that open the same Library screen.
- `http://127.0.0.1:8000/health` for a basic readiness check.
- `http://127.0.0.1:8000/docs` for local OpenAPI documentation.

The web UI uses relative asset/API paths so it also works behind a path prefix (e.g. HA ingress).

### Environment

Settings are read from env vars (prefix `BIBLIOMIA_`) or a local `.env`:

- `BIBLIOMIA_DATABASE_URL` (default `sqlite:///./bibliomia.db`; add-on uses `sqlite:////data/bibliomia.db`)
- `BIBLIOMIA_DEFAULT_OWNER_NAME` (default selection in the owner dropdown)
- `BIBLIOMIA_HOUSEHOLD_MEMBERS` (JSON array, e.g. `["Mia","Alex"]`; populates the owner dropdown and Library owner filter)
- `BIBLIOMIA_GOOGLE_BOOKS_API_KEY` (optional)
- `BIBLIOMIA_HARDCOVER_API_TOKEN` (optional; Hardcover metadata provider)
- `BIBLIOMIA_METADATA_TIMEOUT_SECONDS`
- `BIBLIOMIA_ROOT_PATH` (optional, for reverse-proxy/ingress prefix)
- `BIBLIOMIA_GUEST_ACCESS` (`full` or `checkout_only`; default `full` in code, add-on defaults to `checkout_only`)

## Validation

Run lint and tests before pushing:

```sh
UV_CACHE_DIR=.uv-cache uv run ruff check .
UV_CACHE_DIR=.uv-cache uv run pytest
```

The test suite uses temporary SQLite databases and does not modify `bibliomia.db`.
