# Bibliomia 1.0 Product Spec & Roadmap

Status: Active
Last updated: 2026-12-29

## 1. Product summary

Bibliomia is a self-hosted household library catalog and lending app that runs
as a Home Assistant add-on. It is intended for any Home Assistant household,
not only the original author's setup.

Users can:

- Catalog physical books by ISBN or manual entry.
- Fetch and review metadata from multiple book providers.
- Track individual copies, shelves, owners, and lending state.
- Check books out and return them, with due dates and loan history.
- Browse and lend books to household members and optional LAN guests.
- Keep library data local and included in Home Assistant backups.

## 2. Product principles

- **Home Assistant first:** installation, access, updates, and backups should
  fit naturally into Home Assistant OS.
- **Mobile first:** scanning, browsing, checkout, and return must be usable on
  a phone.
- **Local and private by default:** no hosted service, analytics, or required
  cloud account.
- **Capability-based access:** Home Assistant ingress is the household admin
  surface; optional direct LAN access is limited to guest circulation flows.
- **Safe upgrades:** migrations and existing data must survive add-on updates.
- **Readable and forgiving UI:** metadata mistakes are editable; destructive
  actions are confirmed; errors explain what to do next.

## 3. Current baseline (v1.0.2)

Already shipped:

- HAOS add-on with ingress sidebar panel, final Bookmark House icon/logo, and
  flat Pine & Brass charcoal/light UI.
- Single Library screen with Scan and Book detail sheets, URL-persisted search,
  filters, active-filter chips, sorting, grid/list views with density, and
  Title / Authors / Genres browse modes.
- Add Book page with ISBN scan/manual lookup, title/author search and metadata
  lookup for no-ISBN books, cover picker, per-field metadata conflict review
  (including None/keep-current options for every field), inline location
  creation, and required owner selection.
- Camera barcode scanning on HTTPS and photo barcode scanning on plain HTTP,
  with a lazy-loaded local OCR fallback that reads printed ISBNs when a scanned
  barcode is not an ISBN.
- Metadata providers: Hardcover (primary when configured), Google Books, Open
  Library, Library of Congress, Wikidata/Wikipedia, and OpenAlex.
- Canonical genres, series/subtitle handling, cleaned full descriptions,
  year-only publication dates, and Unicode normalization.
- Copies, locations, inventory codes, move/remove, and bulk manage copies.
- Borrowers, checkout, return, loan history, and due-date data.
- Admin-only Active loans view, owner settings sheet, accessible sheets, and
  inline destructive-action confirmations.
- Home Assistant `person.*` household member discovery and configurable
  owner defaults/fallbacks.
- Guest LAN mode (`guest_access=checkout_only`) with browse and circulation.
- CI, PR policy, version consistency, migration coverage, and multi-arch GHCR
  publishing workflows.

v1.0.2 is the current public Home Assistant add-on release baseline.

## 4. v1.0.0 goals

1. Make the default guest checkout flow work end to end and prevent regressions.
2. Establish release quality gates: CI, version consistency, migration coverage.
3. Remove dead legacy assets and make documentation match the shipped app.
4. Add an admin-only active-loans view with due dates, overdue highlighting,
   and return actions.
5. Improve accessibility, confirmation safety, and summary clarity.
6. Present Bibliomia as a polished, installable add-on for any HA household.

## 5. Non-goals for 1.0.0

Deferred to post-1.0:

- Catalog/loan export and import.
- Work/edition grouping.
- Custom Home Assistant integration/services/sensors.
- Copy condition tracking.
- Normalized author/genre tables.
- Public internet exposure or a new authentication system.
- Large structural refactor of the monolithic route/metadata modules.

## 6. Decisions

- **License:** MIT.
- **Owner options:** The primary owner options are the names of the
  individuals with Home Assistant accounts (`person.*` entities). An optional
  `owner_persons` configuration list can restrict which HA `person.*` accounts
  appear as owner options (matching entity IDs or friendly names); leaving it
  empty includes all discovered HA persons. Admins can also choose the subset
  with checkboxes in the in-app **Owner settings** sheet; that selection is
  persisted in `app_settings`, overrides `owner_persons` until reset, and is
  editable only by admins. A configured `household_members` list remains
  available as fallback/additional names when discovery is unavailable or a
  person has no entity. The user chooses the default owner through add-on
  configuration (`default_owner_name`); it is preselected only when it matches
  an available owner, otherwise the UI shows a neutral placeholder. No personal
  name is baked into public defaults, and copy validation uses the same
  resolved owner list as `/v1/access`.
- **Active loans visibility:** Admin-only for now. Guests must not see the
  Active loans menu or sheet; guest return flows must continue to work.
- **Icon/logo:** `bibliomia-addon/icon.png` and `bibliomia-addon/logo.png` use
  the final Pine & Brass Bookmark House artwork derived from
  `docs/branding/icon-master.png` and `docs/branding/logo-master.png`.
- **Visual system:** Dark mode is the default and uses a warm neutral charcoal
  canvas (`#151512`); light mode uses warm parchment (`#f4eee2`). Pine-tinted
  active/selected surfaces, filter chips, hover states, and informational
  banners add the brand pine while the header and panels keep neutral surfaces.
  Deep pine `#214e43`, brass `#d99a4e`, cream `#f7f0df`, parchment `#cfc3aa`,
  and terracotta `#c46b4d` form the brand accents. Primary actions are brass in
  dark mode and pine in light mode. Controls and covers use flat 2px geometry
  and sheets use 3px geometry, with no pill controls, card stacks, gradients,
  or decorative illustrations. Fraunces and DM Sans are bundled locally with
  their licenses; no external font requests are made. See `docs/DESIGN.md`.
- **Guest access trust model:** The optional guest port is for trusted home LAN
  use only. Do not expose it directly to the public internet.
- **Backup/export:** Home Assistant backups cover `/data/bibliomia.db` for
  1.0. Export/import is a future feature.

## 7. Functional requirements

### 7.1 Installation and onboarding

- Users can add the repository URL in Home Assistant and install Bibliomia.
- The add-on appears in the sidebar and opens through ingress.
- Owner options come from Home Assistant `person.*` accounts; default selection
  is configurable by the user.
- Optional provider keys are documented clearly.
- Add-on metadata includes name, description, icon, and logo.

### 7.2 Library

- The Library remains the home screen with no top-level tabs.
- Search, filters, chips, sorting, view/density controls, and browse modes work
  for household and guest roles where permitted.
- Books open in a detail sheet with metadata, copies, history, and circulation.
- The header summary accurately distinguishes books/copies and can expose
  active/overdue loan information.

### 7.3 Cataloging and metadata

- Existing ISBN, title/author search, manual entry, cover picker, and conflict
  review workflows remain supported.
- No-ISBN manual entries and book detail refreshes can look up metadata by
  title and author; conflict review supports per-field provider choices or
  None/keep-current for every field, including title and authors.
- Scanning a non-ISBN barcode falls back to local, lazy-loaded OCR for printed
  ISBN-10/ISBN-13 candidates with validation, candidate choice, and manual
  fallback; OCR assets are bundled and make no external requests.
- Metadata providers, confidence/cleanup logic, and editable fields remain
  documented and covered by existing tests.
- Adding a copy requires owner and location and handles existing copies and
  likely duplicates.

### 7.4 Circulation

- Checkout creates a loan with optional due date; return updates loan and copy.
- Borrower identity matching remains documented and tested.
- An admin-only Active loans view shows all outstanding loans with:
  - book title and author,
  - borrower,
  - location and inventory code when available,
  - checkout date, due date, and overdue state,
  - a return action with confirmation.
- Overdue state in loan records agrees with `/v1/summary`.

### 7.5 Guest access

- Direct non-ingress access in `checkout_only` mode permits only:
  - browse/search/filter/detail reads,
  - metadata resolution by ISBN,
  - submission of checkout and return.
- Guest UI can load genres, authors, and browse modes without 403 errors.
- Admin mutations and admin pages remain blocked for guests.
- Guest flow resolve → checkout → return is covered by automated tests.
- Documentation clearly states the guest port is LAN-only and untrusted beyond
  the home network.

### 7.6 Administration and owners

- Admin-only actions remain add/edit/remove/move/master-data management.
- Household owner options come from HA `person.*` accounts merged with
  configured fallback names.
- Copy create validation accepts the same resolved owner list shown in the UI.
- Default owner selection is user-configurable and never baked into public
  defaults.
- Destructive actions require confirmation.

### 7.7 Data and upgrades

- Fresh databases upgrade to head with Alembic.
- Existing databases upgrade across schema revisions without data loss.
- SQLite data remains in `/data` and is included in HA backups.
- Backup, restore, update, and cache-troubleshooting steps are documented.

### 7.8 Accessibility and UX

- Sheets move focus in, restore focus on close, and close with Escape/backdrop.
- Controls are keyboard accessible and have accessible labels.
- Loading, empty, error, and network-failure states are clear.
- Core flows work at narrow mobile widths.
- Shared design tokens, locally bundled fonts, an inline SVG icon set, visible
  focus rings, and non-color-only statuses are used consistently across pages.
- Theme selection defaults to dark, follows the Home Assistant parent theme when
  embedded without a stored preference, and updates `meta[name="theme-color"]`.

## 8. Non-functional requirements

- **Platform:** Home Assistant OS add-on, linux/amd64 and linux/arm64 images.
- **Storage:** SQLite at `/data/bibliomia.db`.
- **Scale:** household library scale; no pagination requirement for 1.0.
- **Browsers:** current mobile/desktop Safari, Chrome, and HA app WebView.
- **Camera scanning:** works with HTTPS live camera and HTTP photo fallback,
  with local OCR fallback for non-ISBN barcodes and no external OCR requests.
- **Quality:** CI must pass lint, tests, and JS syntax checks before publishing.
- **Documentation:** README is user-facing; developer/architecture docs separate.
- **Trust model:** HA ingress is authenticated admin; direct port is optional
  trusted-LAN guest access. Do not expose directly to the public internet.

## 9. Release milestones

| Release | Theme | Issues |
| --- | --- | --- |
| v0.2.0 | Hardening, cleanup, release guardrails | 1–5 |
| v0.3.0 | Admin active loans and UX polish | 6–8 |
| v0.4.0 | Flat Pine & Brass charcoal UI overhaul | 24–30 |
| v0.4.1 | Library grid cover alignment fix | 44 |
| v1.0.0 | Owner onboarding, final docs verification, public HA add-on release | 9–11, 31 |
| v1.0.1 | UI polish, pine palette, location deletion, compact Add Book preview | 50, 52, 54, 55, 58 |
| v1.0.2 | Launch prep, sticky controls, select polish, legacy cleanup | 62, 64, 66, 68, 70, 72, 74 |
| Post-1.0 | Future enhancements | Backlog |

## 10. Definition of done for v1.0.0

- All v0.2.0/v0.3.0/v0.4.0/v1.0.0 issues closed.
- CI green on main and the v1.0.0 tag.
- No guest-access regressions; full guest flow manually verified.
- Active loans view is admin-only and verified for active, overdue,
  no-due-date, and returned loans.
- Owner options come from HA person accounts with configurable default and
  working fallback.
- Fresh and upgraded database tests pass.
- README and add-on docs are accurate and user-facing.
- Add-on installs/updates from the repository and retains data.
- Image published to GHCR for v1.0.0 and version shown everywhere is 1.0.0.

## 11. Post-1.0 backlog

- Catalog/loan export and import
- Work/edition grouping
- Custom Home Assistant integration and services/sensors
- Copy condition tracking
- Normalized author/genre tables
- Additional metadata provider tuning
- Additional brand or marketing artwork
