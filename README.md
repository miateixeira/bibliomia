# Bibliomia

Bibliomia is a self-hosted system for cataloging and lending a household's physical books. It runs beside Home Assistant: Bibliomia owns library records and circulation rules, while Home Assistant provides dashboard links, status, and automations.

## Goals

- Scan ISBN barcodes to inventory physical books.
- Fetch and edit book metadata automatically.
- Track individual copies, shelf locations, availability, and full loan history.
- Offer mobile-first add, checkout, return, browse, and search pages.
- Expose useful library status and controls in Home Assistant.
- Keep household lending data local by default.

## System architecture

```text
Phone / desktop browser                    Home Assistant
  add-copy, browse, checkout                  dashboards, REST sensors,
  return, checkout QR form                    links, automations
             |                                      |
             +-------------- HTTPS -----------------+
                                |
                         Bibliomia service
              FastAPI + SQLAlchemy + mobile web UI
                   |                 |
              SQLite DB      Metadata provider adapters
                           Open Library -> Google Books
```

Bibliomia is a separate service from Home Assistant OS, deployed in a sibling VM or Linux container on the same hypervisor host. Home Assistant must consume Bibliomia's stable API rather than access the database directly. This keeps data ownership, backups, and upgrades straightforward.

## Core model

The key design choice is to distinguish bibliographic metadata from owned objects:

- **Book:** shared edition-level metadata, including title, authors, publisher, cover, and identifiers.
- **Copy:** one physical object owned by the household. It has a location, owner name, optional internal inventory code, and lending state.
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
- Metadata preview from Open Library, with Google Books as an optional fallback when configured.
- `books`, `book_identifiers`, `locations`, and `copies`.
- A development seed location named `Test Location`.
- Free-text `copies.owner_name`; this can become a separate owners table later if ownership needs more structure.

V1 excludes, but keeps room for:

- borrowers and loans (delivered in phase 4);
- checkout and return flows;
- Home Assistant REST sensors and dashboards;
- subject, genre, and advanced browsing metadata;
- copy condition tracking.

### Initial schema

| Table | Purpose | Key fields |
| --- | --- | --- |
| `books` | Bibliographic record | `id`, `title`, `subtitle`, `authors_json`, `description`, `publisher`, `published_date`, `cover_url`, `metadata_source`, timestamps |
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

1. The browser scanner sends a raw barcode to `POST /v1/books/resolve`.
2. The API normalizes and validates ISBN-10/ISBN-13 checksums, then searches local records first.
3. For an unknown ISBN, the metadata service queries Open Library.
4. If data is unavailable or incomplete, it falls back to Google Books.
5. The API returns normalized metadata, source provenance, and warnings for review.
6. The user confirms or edits it, selects a location, and creates a physical copy.

Provider data is an editable starting point, not permanent truth. Store provenance and diagnostic fetch outcomes so bad or incomplete imports can be understood and corrected.

**Barcodes are not always ISBNs.** `resolve` classifies raw scans by length and checksum before treating them as identifiers: Bookland EAN-13 (`978`/`979` prefix) is the ISBN-13; ISBN-10s are canonicalized to ISBN-13; UPC-A, EAN-8, and non-book EAN-13 barcodes are recognized but carry no ISBN, so the API returns a `kind` plus actionable guidance ("enter the ISBN printed above the barcode") rather than an error. Recorded decision: no provider lookup is attempted on raw non-ISBN codes (retailer-allocated UPCs rarely resolve); revisit only if demand appears.

## API

All JSON endpoints are versioned under `/v1`; the scanner/browse UI is served under `/`. FastAPI's OpenAPI documentation is exposed at `/docs` only to trusted local administrators.

| Area | Endpoint examples | Role |
| --- | --- | --- |
| Health | `GET /health` | Readiness/liveness monitoring |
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

The web interface is mobile-first and uses browser-camera scanning, initially with `html5-qrcode`, with manual ISBN entry as a fallback.

- **Add copy:** scan → review/edit metadata → select location → save.
- **Checkout:** open the universal checkout QR → enter/select borrower → scan book → confirm.
- **Return:** scan book → confirm return → show the copy's stored location so the user knows where to reshelve it.
- **Duplicates:** an ISBN scan must show all matching available copies with their location and inventory code.

The physical QR code for circulation is universal, for example `https://library.home/checkout`. It opens the checkout flow only and never carries an API credential or administrator authority. Shelf and room locations are stored on each copy for browsing, inventory, and return instructions, not for choosing a checkout context.

## Security

Initial access modes:

- Trusted LAN browser pages protected by a shared admin token or reverse-proxy authentication.
- A separate long-lived, scoped API token for Home Assistant.

For checkout pages, use a separate restricted flow, initially protected by a shared household PIN if needed. Rate-limit it, validate all input, configure CORS explicitly, and do not expose the service publicly unless it is behind a deliberate VPN or secure reverse proxy.

## Home Assistant integration

Start with Home Assistant's built-in REST integration instead of maintaining a custom integration.

Suggested data endpoints:

- `GET /v1/summary`: book/copy totals, available and checked-out counts, overdue count, and timestamp.
- `GET /v1/loans/active`: current loans for a dashboard card or automation.
- `GET /health`: availability binary sensor.

Suggested dashboard elements:

- A library summary card linking to Bibliomia browse.
- “Add a book,” “Checkout,” and “Return” buttons opening the mobile UI.
- An active-loans/overdue card.

A future custom integration can add native entities and services, but it should call the same HTTP API and never SQLite directly.

## Deployment

```text
Physical PC / hypervisor
├── Home Assistant OS VM
│   └── dashboards, REST integration, automations
└── Bibliomia VM or Linux container
    ├── FastAPI application
    ├── optional Caddy/Nginx reverse proxy
    └── persistent data volume
        ├── bibliomia.db
        └── backups/
```

The recommended first deployment is Docker Compose in a small Debian/Ubuntu VM or container:

- The application image is stateless; SQLite lives on a persistent mounted volume.
- Enable SQLite WAL mode, a busy timeout, and short write transactions.
- Back up SQLite consistently (for example with SQLite's backup facility) to a host-backed directory and copy backups off-host on a schedule.
- Use health checks and restart policies.
- Add Caddy/Nginx for HTTPS, friendly local DNS, or authentication; otherwise bind the service to the trusted LAN only.

SQLite suits a single household service with modest concurrency. Keep migrations portable through SQLAlchemy and Alembic, then migrate to PostgreSQL if concurrent clients, multiple app instances, remote replicas, or reporting workload demand it.

## Planned layout

```text
app/
  api/              # route modules and request/response schemas
  core/             # settings, auth, logging, ISBN utilities
  db/               # SQLAlchemy models, session, Alembic migrations
  services/         # metadata adapters, cataloging, circulation
  web/              # scanner/browse pages and static assets
tests/
  api/
  services/
  integration/
deploy/
  compose.yaml
  Caddyfile         # optional
  home-assistant/   # sample REST sensors and dashboard snippets
docs/
  decisions/        # architecture decision records
```

## Local development

V1 uses `uv` for Python dependency management. After installing `uv`, set up the project with:

```bash
uv sync --extra dev
uv run alembic upgrade head
uv run bibliomia seed-dev
uv run uvicorn app.main:app --reload
```

The development seed command creates a single location named `Test Location`. It is explicit rather than automatic startup behavior so running the app does not unexpectedly mutate production data.

Run tests with:

```bash
uv run pytest
```

## Technology choices

| Concern | Choice | Why |
| --- | --- | --- |
| Backend | FastAPI | Typed contracts, generated API docs, and a focused Python service |
| Tooling | `uv` | Fast local setup, reproducible lockfile, and Docker-friendly dependency caching |
| Database | SQLite + SQLAlchemy + Alembic | Simple operations now with an orderly PostgreSQL path |
| Metadata | Open Library → Google Books | Free primary ISBN data with a pragmatic fallback |
| Scanning | Browser camera + `html5-qrcode` | No native app or special hardware |
| UI | Server-served mobile web pages | Works from Home Assistant links and a universal checkout QR code |
| HA integration | REST first | Low maintenance and clear ownership boundaries |
| Deployment | Docker Compose beside HA OS | Keeps the HA appliance isolated |

## Implementation phases

1. Foundation: repository setup, settings, database models/migrations, health check, and verified backups. — **done**
2. Cataloging: ISBN validation, provider adapters, books/copies/locations API, metadata editing. — **done**
3. Mobile UX: scanner-enabled add, search/browse, checkout QR, and return guidance. — **in progress** (scanner, add-copy save, checkout, and return pages live at `/`, `/checkout`, `/return`; browse/search remain)
4. Circulation: borrowers, transactional checkout/return, active loans, and history. — **done**
5. Home Assistant: REST sensors, dashboard snippets, and optional due-date automation. — **not started**
6. Hardening: scoped tokens, proxy setup, audit logs, tests, and disaster-recovery tests. — **not started**

## Deferred work (recorded)

Intentional deferrals and open follow-ups from development so far, consolidated here:

- **Work abstraction** (editions of the same work) — see "Edition vs. work" under Core model.
- **Mobile UX completion:** browse/search page (add-copy save flow is live).
- **Editing API:** `PATCH` for `books`, `copies`, and `locations` (the endpoint table above anticipates these; not yet implemented).
- **HTTPS and deployment:** Caddy reverse proxy + Docker Compose; **required before phone camera scanning** — browsers grant camera access only over HTTPS or `localhost`, so scanning works on desktop/`localhost` today.
- **Home Assistant:** REST sensors and dashboard snippets (phase 5).
- **Hardening:** scoped tokens (admin + Home Assistant), a checkout PIN, rate limiting, explicit CORS, audit logs, and backup recovery tests (phase 6).
- **Richer cataloging, only when browsing demands it:** owners table replacing free-text `copies.owner_name`, copy `condition` tracking, and normalized author/subject/genre tables.
- **Non-ISBN barcode lookup:** currently guidance-only by design (see ISBN workflow); revisit only if demand appears.
- **Technical debt:** ruff sweep (unsorted imports, `B008` `Depends()` idiom) and metadata-resolver unit-test coverage.

## Decisions to make before code

- Repository name and local hostname (for example, `bibliomia` and `library.home`).
- Whether the universal checkout flow needs a shared PIN or is open to anyone on the trusted LAN.
- Whether each copy gets an internal inventory label besides its ISBN.
- Backup destination and recovery-test cadence.
- Project license (MIT or Apache-2.0 are sensible options for a publicly shared personal project).
