<p align="center">
  <img src="docs/branding/logo-master.png" alt="Bibliomia" width="360">
</p>

<p align="center">
  <a href="https://github.com/miateixeira/bibliomia/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/miateixeira/bibliomia/ci.yml?branch=main&amp;style=flat-square&amp;label=CI&amp;labelColor=151512" alt="CI status"></a>
  <a href="https://github.com/miateixeira/bibliomia/releases"><img src="https://img.shields.io/github/v/release/miateixeira/bibliomia?style=flat-square&amp;labelColor=214e43&amp;color=8b5c22" alt="Latest release"></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/miateixeira/bibliomia?style=flat-square&amp;labelColor=a9553b&amp;color=1c3a32" alt="License: MIT"></a>
  <a href="bibliomia-addon/DOCS.md"><img src="https://img.shields.io/badge/Home%20Assistant-add--on-214e43?style=flat-square&amp;labelColor=8b5c22&amp;logo=homeassistant&amp;logoColor=f7f0df" alt="Home Assistant add-on"></a>
  <a href="https://ko-fi.com/niorumia"><img src="https://img.shields.io/badge/donate-Ko--fi-1c3a32?style=flat-square&amp;labelColor=9a432d&amp;logo=kofi&amp;logoColor=f7f0df" alt="Donate on Ko-fi"></a>
</p>

# Bibliomia

Bibliomia is a self-hosted household library catalog and lending app that runs
as a **Home Assistant add-on** (called an **app** in Home Assistant 2026.2+).
Catalog your physical books by ISBN or manually, organize copies by shelf and
owner, and keep track of who has borrowed what — all from your Home Assistant
sidebar.

Your library data stays local in Home Assistant. No hosted service, account,
or telemetry is required.

## Install in Home Assistant

Add this repository directly from your Home Assistant instance:

[![Open your Home Assistant instance and show the add app repository dialog with a specific repository URL pre-filled.](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2Fmiateixeira%2Fbibliomia)

Or add it manually:

1. In Home Assistant, go to **Settings → Apps → Install app** (older versions:
   **Settings → Add-ons → Add-on Store**).
2. Open the three-dot menu and choose **Repositories**.
3. Add this repository URL: `https://github.com/miateixeira/bibliomia`
4. Install **Bibliomia**.
5. Configure the app options, start it, and open **Bibliomia** from the Home
   Assistant sidebar.

The app stores its SQLite database at `/data/bibliomia.db`; Home Assistant
backups include it automatically.

See [bibliomia-addon/DOCS.md](bibliomia-addon/DOCS.md) for app-specific setup
and troubleshooting.

## Screenshots

<p align="center">
  <img src="docs/screenshots/demo.gif" alt="Bibliomia demo: browse the library, open a book, look up an ISBN, and review compact metadata" width="760">
</p>
<p align="center">
  <img src="docs/screenshots/library-grid.png" alt="Bibliomia Library grid view" width="760">
</p>
<p align="center">
  <img src="docs/screenshots/book-detail.png" alt="Bibliomia book detail sheet" width="760">
</p>
<p align="center">
  <img src="docs/screenshots/add-book.png" alt="Bibliomia Add book workspace" width="760">
</p>

## Features

- **Home Assistant sidebar app:** works inside the Home Assistant app and your
  local HA URL through ingress.
- **Scan or enter books:** camera barcode scanning with a photo-capture fallback
  on plain HTTP, a local OCR fallback that reads a printed ISBN when a scanned
  barcode is not an ISBN, manual ISBN entry, title/author search, and manual
  entry for books without ISBNs.
- **Flexible metadata:** Hardcover (optional primary), Google Books, Open
  Library, Library of Congress, Wikidata/Wikipedia, and OpenAlex. Review
  provider conflicts, choose a cover that matches your physical copy, and look
  up metadata by title and author for books without an ISBN.
- **Mobile-first Library:** search, filters, clearable active-filter chips,
  sorting by title/author/series/recent activity, Grid/List views with density
  settings, and Title/Authors/Genres browse modes.
- **Copies and locations:** track multiple copies of a book, shelves/locations,
  owners, inventory codes, and move or remove copies in bulk.
- **Lending:** check out and return books, add due dates, view loan history per
  copy, and (for admins) see all active and overdue loans in one place.
- **Guest access on your home Wi-Fi:** optionally expose a LAN port so guests
  can browse, check out, and return books without a Home Assistant account.
- **Home Assistant integration:** owner options come from Home Assistant
  `person.*` accounts, with a configurable default owner and optional fallback
  names. `/data/bibliomia.db` is included in Home Assistant backups.
- **Dark and light themes**, including following the Home Assistant theme when
  opened in the sidebar.

## Configuration

Configure these options in the add-on's **Configuration** tab:

| Option | Description |
| --- | --- |
| `default_owner_name` | Optional owner preselected in the Add book dropdown. Must match an available owner option to take effect; leave blank to show the neutral “Select an owner” prompt. |
| `owner_persons` | Optional default filter for Home Assistant `person.*` accounts shown as owner options. List entity IDs or friendly names, e.g. `["person.alex", "person.sam"]` or `["Alex", "Sam"]`. Leave empty to include all discovered HA persons. Admins can also pick people via checkboxes in the in-app **Owner settings** sheet; a saved in-app selection overrides this option until reset. |
| `household_members` | Optional fallback/additional owner names. Add names here for household members who do not have a `person.*` entity or when HA discovery is unavailable. Leave empty to rely on HA persons only. |
| `google_books_api_key` | Optional Google Books API key. Recommended so metadata lookups do not hit anonymous daily quotas. |
| `hardcover_api_token` | Optional Hardcover personal API token. When set, Hardcover is used as the primary metadata source ahead of Google Books. Create one at `https://hardcover.app/account/api`. |
| `metadata_timeout_seconds` | Metadata provider timeout in seconds (1–30, default `5`). |
| `guest_access` | `checkout_only` (default, recommended) or `full`. Controls direct LAN access when a guest port is exposed. |

Owner choices are resolved from Home Assistant `person.*` accounts first
(filtered by `owner_persons` when set), then any configured `household_members`
not already present. If no owner options exist yet, add a Home Assistant
person or configure a fallback member before adding books.

### Optional guest LAN port

To let guests use their own phones without a Home Assistant login:

1. In the add-on **Configuration**, map host port `8000/tcp` to a free port
   (for example `8000`).
2. Keep `guest_access` set to `checkout_only`.
3. Print a QR code pointing to `http://<YOUR-HA-LAN-IP>:<PORT>/`.

Guests can browse, search, filter, view book details, scan or enter an ISBN,
check out, and return books. They cannot add books, edit metadata, manage
locations, remove copies, or open the admin Active loans view. Keep the guest
port on your home LAN only; do not expose it to the public internet.

## Using Bibliomia

### Library

The Library is the home screen, with the app header and Library
search/filter/sort controls staying visible while you scroll. Use the search
and filter bar to find books by title, subtitle, series, author, genre, ISBN, or
publisher. Filters cover location, availability, owner, and genre, and active
filters appear as removable chips. Sort by title, author, series, recently
added, or recent activity.

Use the browse control to switch between **Title**, **Authors**, and **Genres**.
Library cards show cover, series, title, author, and year. Tapping a book opens
the detail sheet with metadata, copies, availability, checkout/return actions,
and copy history.

### Adding books

Admins can open **Add book** from the header menu. Scan an ISBN, type one in,
or search by title and author. When a scanned barcode is not an ISBN (for
example a publisher or inventory EAN), Bibliomia uses local OCR to read the
printed ISBN from the image and resolves it automatically or lets you choose
if several are found. Review provider metadata and choose provider
alternatives or **Don't include** for conflicting fields, pick a cover when
several are available, and edit fields if needed.

For books without an ISBN, choose **Enter book manually (no ISBN)**. Use
**Find metadata using title & author** to look up metadata from the configured
providers. Every copy needs an owner and location; you can create a new
location inline while adding a book.

### Editing books and copies

In the book detail sheet, admins can edit book details, refresh metadata
(including title/author lookup for books without an ISBN), move a copy, or
remove a copy. During refresh, choose a provider value or **None (keep
current)** for each conflicting field, including title and authors.

### Checkout, return, and active loans

Open **Scan book**, scan or enter the book's ISBN, and use the book detail
sheet to check it out or return it. You can add an optional due date.

Admins can open **Active loans** from the header menu to see outstanding loans,
overdue books, due dates, borrowers, and copy locations, and to return a copy
without scanning it again.

### Managing the library

Admins have additional actions in the header menu:

- **Add book**
- **Manage locations** to add, activate/deactivate, or permanently delete
  unused shelves (move or remove copies before deleting a location)
- **Manage copies** for bulk moving or removing copies
- **Clean genres** for normalizing existing genre labels
- **Owner settings** to choose which Home Assistant `person.*` accounts appear as owner options
- **Active loans**

Checked-out copies cannot be removed until they are returned. Removing the last
copy of a book deletes the book record.

## Backups, updates, and troubleshooting

### Backups and restore

The database lives at `/data/bibliomia.db` inside the add-on and is included
in Home Assistant backups. For a manual backup or restore, stop the add-on
first, then copy or replace `/data/bibliomia.db` (and any `bibliomia.db-wal`
or `bibliomia.db-shm` files if present). Migrations run automatically on start.

### Updating

Update the add-on from the Home Assistant add-on store. Schema migrations run
automatically on start. See the
[release notes](docs/RELEASE_NOTES.md) for what changed and upgrade
notes.

If the sidebar panel looks outdated after an update, check the version in the
header menu:

1. If it shows an older version, update/reinstall the add-on and restart it.
2. If it shows the current version but the layout is old, clear the Home
   Assistant app cache or open Bibliomia in a normal browser once, then reopen
   the sidebar panel.

### Metadata or scanning issues

- If an ISBN is not found, try **Search by title or author**.
- If scanning does not work, check camera permissions and use manual ISBN entry
  as a fallback. A non-ISBN barcode triggers local OCR to read the printed ISBN
  from the image; if OCR finds no valid ISBN or times out, enter the ISBN
  manually.
- Home Assistant over HTTPS supports live camera scanning; plain HTTP uses the
  photo-capture fallback.
- If provider lookups hit limits, configure `google_books_api_key` or
  `hardcover_api_token`.
- The scan sheet's **Scan diagnostics** section shows camera support, decoder
  attempts and timings, OCR availability/attempts/timings/raw text/candidates,
  and decoded/rejected barcode details for troubleshooting.

## Security and privacy

- Use Home Assistant ingress for full household/admin access. Home Assistant
  handles authentication.
- Only expose the optional guest port on your trusted home LAN. Do not expose
  the guest port or service directly to the public internet.
- Barcode scanning and OCR run locally in your browser. The OCR libraries and
  English traineddata are served by the add-on; scanning and OCR make no
  external requests.
- Bibliomia does not send analytics or telemetry. Metadata lookups send book
  identifiers/titles to the configured metadata providers to retrieve catalog
  data; selected cover images may load from the provider that supplied them.

## FAQ

**Is Bibliomia free and local?**
Yes. Bibliomia is MIT-licensed, and your library lives in
`/data/bibliomia.db` inside Home Assistant with no hosted account or telemetry.
Metadata lookups contact the configured providers; selected cover images may
load from provider URLs.

**Does it work without internet?**
The app, barcode scanning, local OCR, library browsing, and lending work
locally. Fetching new metadata, cover images, and provider lookups need
internet access.

**Does it work with Home Assistant Container or a standalone Docker host?**
The supported install is the Home Assistant app/add-on (Home Assistant OS or
Supervised with Supervisor/ingress). Home Assistant Container does not run
apps/add-ons; a legacy standalone Docker Compose path remains in
[`deploy/`](deploy/README.md) for reference only.

**Will updates preserve my library?**
Yes. Schema migrations run automatically on start, and `/data/bibliomia.db` is
included in Home Assistant backups. Back up `bibliomia.db` (plus any
`-wal`/`-shm` files if present) before major updates.

**Do guests need Home Assistant accounts?**
No. Optionally map the guest port with `guest_access: checkout_only` (the
default); guests can browse, search, scan or enter ISBNs, check out, and return
books on your LAN. Keep the guest port LAN-only and never expose it publicly.

**Is scanning or OCR cloud-based?**
No. Barcode decoding and OCR assets (Tesseract.js/WASM/English traineddata) are
vendored with the app, loaded only when a non-ISBN barcode needs OCR, and make
no external requests. Manual ISBN entry is always available.

## Development and contributing

The contributor workflow (one issue → one branch → atomic commits → one pull
request) is described in [`CONTRIBUTING.md`](CONTRIBUTING.md); AI agents must
also follow [`AGENTS.md`](AGENTS.md). After cloning, enable the repository hooks
with:

```sh
./scripts/setup-dev.sh
```

Developer setup, architecture, API, migration, and testing instructions are in
[`docs/DEVELOPMENT.md`](docs/DEVELOPMENT.md). The product spec and roadmap are
in [`docs/SPEC.md`](docs/SPEC.md).

- Report bugs or request features:
  https://github.com/miateixeira/bibliomia/issues
- License: MIT — see [`LICENSE`](LICENSE).

## Legacy standalone deployment

The previous Docker Compose/Caddy standalone deployment remains in
[`deploy/`](deploy/README.md) for reference only. Installing the Home Assistant
add-on is the recommended path.
