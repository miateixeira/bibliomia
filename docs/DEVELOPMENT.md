# Bibliomia Development Guide

This document covers local development, architecture, testing, and contributing.
For user installation and usage, see the [README](../README.md) and the
[Home Assistant add-on docs](../bibliomia-addon/DOCS.md). The 1.0 product spec
and roadmap live in [docs/SPEC.md](SPEC.md).

## Requirements

- Python 3.12+
- [uv](https://docs.astral.sh/uv/) for dependency management
- Node.js (only for `node --check` JavaScript syntax validation)

## Local setup

```sh
uv sync --extra dev
cp .env.example .env
```

Edit `.env` with your local settings and placeholders:

```sh
UV_CACHE_DIR=.uv-cache uv run alembic upgrade head
UV_CACHE_DIR=.uv-cache uv run bibliomia seed-dev
UV_CACHE_DIR=.uv-cache uv run uvicorn app.main:app --reload
```

Useful local URLs:

- `http://127.0.0.1:8000/` — Library
- `http://127.0.0.1:8000/add` — Add book (admin)
- `http://127.0.0.1:8000/locations` — Manage locations (admin)
- `http://127.0.0.1:8000/health` — health/version check
- `http://127.0.0.1:8000/docs` — OpenAPI documentation (admin/local only)

The web UI uses relative asset and API paths so it works behind Home Assistant
ingress path prefixes as well as at the root locally.

### Environment variables

Settings are read from environment variables prefixed with `BIBLIOMIA_`, or
from a local `.env` file. See `.env.example` for a complete template.

| Variable | Purpose |
| --- | --- |
| `BIBLIOMIA_DATABASE_URL` | SQLite URL. Local default: `sqlite:///./bibliomia.db`; add-on uses `sqlite:////data/bibliomia.db`. |
| `BIBLIOMIA_DEFAULT_OWNER_NAME` | Optional owner preselected in the Add book dropdown. Must match an available owner; blank/unmatched shows the placeholder. |
| `BIBLIOMIA_OWNER_PERSONS` | Optional JSON array restricting which Home Assistant `person.*` accounts appear as owner options by default. Entries may be entity IDs (e.g. `person.alex`) or friendly names; empty includes all HA persons. An admin selection saved via the in-app Owner settings sheet overrides this until reset. |
| `BIBLIOMIA_HOUSEHOLD_MEMBERS` | Optional JSON array of fallback/additional owner names. In the add-on, Home Assistant `person.*` names are discovered first; configured names fill in missing entities or fallback when discovery is unavailable. |
| `BIBLIOMIA_GOOGLE_BOOKS_API_KEY` | Optional Google Books API key. |
| `BIBLIOMIA_HARDCOVER_API_TOKEN` | Optional Hardcover API token; makes Hardcover the primary metadata provider. |
| `BIBLIOMIA_METADATA_TIMEOUT_SECONDS` | Metadata provider request timeout (1–30 seconds). |
| `BIBLIOMIA_ROOT_PATH` | Optional path prefix for reverse proxy/ingress deployments. |
| `BIBLIOMIA_GUEST_ACCESS` | `full` for local development, `checkout_only` for limited direct LAN guest access. The add-on defaults to `checkout_only`. |

Do not commit `.env` files or provider tokens. `.env` is ignored by git.

## Project layout

```text
app/
  api/              FastAPI routes and Pydantic schemas
  core/             Settings, ISBN, genre, description, publication helpers
  db/               SQLAlchemy models, base, and session helpers
  services/         Metadata providers and HA household member discovery
  web/              HTML pages, static JS/CSS, and vendored scanner assets
alembic/            Database migrations
tests/              API, metadata, description, web, ISBN, and HA member tests
bibliomia-addon/    Home Assistant add-on packaging and docs
deploy/             Legacy standalone Docker/Caddy deployment (optional)
docs/               Product spec, roadmap, and development guide
```

## Architecture overview

- **Backend:** FastAPI + SQLAlchemy + SQLite, migrated with Alembic.
- **Frontend:** Server-served HTML plus vanilla JS/CSS, no build step or Node
  dependency at runtime. Scanner assets are vendored under
  `app/web/static/vendor/`, including html5-qrcode, zxing-wasm, and lazy-loaded
  Tesseract.js OCR assets (`tesseract.min.js`, `tesseract-worker.min.js`,
  `tesseract.js-core` SIMD-LSTM WASM core, and `tessdata/eng.traineddata.gz`).
  License files for each vendored asset are colocated in `vendor/`; OCR assets
  are only fetched when a non-ISBN barcode needs printed-ISBN fallback, and all
  scanning/OCR requests stay local.
- **Access:** Home Assistant ingress requests are household admin; direct
  non-ingress access is guest-limited when `guest_access=checkout_only`. The
  API enforces the same boundary as the UI.
- **Metadata:** ISBN resolution and metadata fields come from Google Books,
  optional Hardcover, Open Library, Library of Congress, Wikidata/Wikipedia,
  and OpenAlex. Provider descriptions are scored/cleaned, descriptions are
  preserved in full, genres are canonicalized, and publication dates are stored
  as 4-digit years.
- **Data model:** `Book` is edition-level metadata; `Copy` is an owned physical
  object with owner, location, inventory code, and status; `Loan` records each
  checkout/return for a copy and borrower.

### API summary

All JSON endpoints are versioned under `/v1`. FastAPI OpenAPI docs are at
`/docs` for trusted local admins.

| Area | Examples |
| --- | --- |
| Health/access | `GET /health`, `GET /v1/access` |
| Metadata | `POST /v1/books/resolve`, `POST /v1/books/lookup-metadata`, `POST /v1/books/{id}/refresh-metadata` |
| Books | `GET /v1/books`, `GET/PATCH /v1/books/{id}`, `/v1/authors`, `/v1/genres`, `/v1/series` |
| Copies | `GET/POST /v1/copies`, `PATCH/DELETE /v1/copies/{id}`, bulk move/delete |
| Locations | `GET/POST /v1/locations`, `PATCH /v1/locations/{id}` |
| Borrowers | `GET/POST /v1/borrowers`, `PATCH /v1/borrowers/{id}` |
| Loans | `POST /v1/loans`, `GET /v1/loans`, `GET /v1/loans/active`, `POST /v1/loans/{id}/return` |
| Summary | `GET /v1/summary` |
| Owner settings | `GET/PUT/DELETE /v1/owner-settings` (admin; saved selection stored in `app_settings`) |

Checkout matching: explicit contact match (email, then phone), then unique
case-insensitive borrower display name, otherwise create a new borrower (phone
or email required). Ambiguous name matches return 409.

## Database and migrations

The add-on runs `alembic upgrade head` on startup. For local changes:

```sh
UV_CACHE_DIR=.uv-cache uv run alembic upgrade head
UV_CACHE_DIR=.uv-cache uv run alembic revision -m "describe change"
```

Add a migration for every schema change. Do not edit the model without a
migration. `tests/test_migrations.py` verifies both a fresh database reaching
`head` and an upgrade from an earlier schema revision with seeded data. The
test suite uses temporary SQLite databases and must not modify a developer's
local `bibliomia.db`.

## Validation

Run checks before pushing:

```sh
UV_CACHE_DIR=.uv-cache uv run ruff check .
UV_CACHE_DIR=.uv-cache uv run pytest -q
for file in app/web/static/*.js; do node --check "$file"; done
```

Useful targeted commands:

```sh
UV_CACHE_DIR=.uv-cache uv run pytest -q tests/test_api.py
UV_CACHE_DIR=.uv-cache uv run pytest -q tests/test_metadata.py
UV_CACHE_DIR=.uv-cache uv run pytest -q tests/test_web.py
```

Ruff uses a 100-character line length and targets Python 3.12. The frontend has
no bundler; keep JavaScript compatible with current mobile Safari/Chrome and
run `node --check` after edits.

CI runs the same checks on pull requests and pushes to `main`
(`.github/workflows/ci.yml`). Image publishing calls that workflow as a
required check, so images are only built after lint, tests, and JS syntax
checks pass.

## Versioning and releases

The running version is stored in `app/version.py`. Keep these in sync when
releasing:

- `app/version.py`
- `bibliomia-addon/config.yaml`
- `pyproject.toml`
- `uv.lock` (refresh with `uv lock` after updating `pyproject.toml`)

`tests/test_version.py` fails if any of these versions drift apart, and the
frozen dependency install in CI also requires `uv.lock` to match
`pyproject.toml`.

Release checklist:

1. Open a release issue and branch from updated `origin/main`
   (`./scripts/start-issue.sh <issue> release-vX-Y-Z`).
2. Bump the version in all files above (`uv lock` after `pyproject.toml`).
3. Add an entry to `bibliomia-addon/CHANGELOG.md`, update
   `docs/RELEASE_NOTES.md` for major releases, and update docs if behavior or
   packaging changed.
4. Run `ruff check .`, `pytest -q`, and the `node --check` frontend checks, open
   a PR, and merge it after review and green CI.
5. On merged `main`, create the `vX.Y.Z` tag on the release commit and push the
   tag.
6. Verify the GHCR image workflow succeeds for the tag.

Releases are merged through the issue/PR workflow, tagged `vX.Y.Z` on `main`,
and published as multi-arch GHCR images by `.github/workflows/publish-image.yml`.
See `docs/SPEC.md` for the 1.0 roadmap.

## Contributing

- Open an issue for bugs or feature proposals:
  https://github.com/miateixeira/bibliomia/issues
- Keep changes focused and include tests for backend behavior and web markup or
  script contracts when UI behavior changes.
- Preserve the capability-based guest/admin boundary and update tests for both
  roles when touching access rules.
- Do not include real provider tokens, household personal data, or local
  database files in commits.

## License

MIT — see [LICENSE](../LICENSE).
