# Changelog

## 1.0.2

- Restore the neutral charcoal/parchment app header while keeping pine-tinted active controls, filter chips, hover surfaces, and dark banners; make both the app header and Library search/filter/sort controls sticky together and keep the Add Book sticky copy panel below the header.
- Apply the custom theme-aware chevron and proper right padding to every select dropdown (Library filters/sort/density, Add Book, Manage copies, and Move copy).
- Prepare launch documentation and assets: refreshed README screenshots with real book covers in a compact 2×2 grid, one-click My Home Assistant install link, FAQ, current Apps/Add-ons install wording, social preview artwork, themed README badges with adjacent-color alternation, and a Ko-fi donation link.
- Remove the Clean genres admin action (genres normalize automatically on edit/import), remove legacy standalone Docker/Caddy deployment files and unused add-on `build.yaml`, move the production entrypoint to the repo root, and clean dead CSS, unused icons, legacy JS/Python helpers, and stale docs references.

## 1.0.1

- Polish the Library and Book detail UI: consistent inset select chevrons, readable Grid card hover states, removed visible Compactness label, close the Book detail sheet when filtering by author/series, and make the whole app header sticky instead of the Library controls.
- Add more pine to the UI with a deep pine sticky header and pine-tinted active, selected, hover, chip, and banner surfaces while preserving AA contrast in light and dark themes.
- Add permanent deletion for unused locations: `DELETE /v1/locations/{id}` with copy/child-location safety checks, plus a confirmed Delete action on the Locations page.
- Compact the Add Book found-metadata preview into a small cover/title/author/source/ISBN/conflict-count row, remove description duplication, show conflict field counts, and clamp title-search descriptions to two lines.
- Fix the add-on README logo link so it renders correctly in Home Assistant's add-on view.

## 1.0.0

- Publish the first stable Home Assistant add-on release of Bibliomia: household cataloging, multi-provider metadata, covers, copies, locations, owners, lending with due dates and loan history, admin active loans, guest circulation, backups, and multi-arch GHCR images.
- Add a local, lazy-loaded OCR fallback for non-ISBN barcodes that reads printed ISBN-10/ISBN-13 candidates from photos or live camera frames with validation, normalization, single-match resolution, selectable candidates, timeout/error manual fallback, throttled live retries, and OCR diagnostics; all OCR assets are vendored and make no external requests.
- Add title/author metadata lookup for books without an ISBN in Add Book and Book detail Refresh metadata, and allow `None (keep current)` / `Don't include` conflict choices for every field including title and authors.
- Finalize v1.0 user, add-on, and developer documentation with current README screenshots, add docs/packaging consistency tests, and align the release checklist with the issue/branch/PR workflow.

## 0.4.1

- Top-align Library grid cards so book covers line up across each row regardless of metadata length.

## 0.4.0

- Adopt the final Pine & Brass **Bookmark House** icon, logo, favicon, and Apple touch assets, plus README branding.
- Rebuild the UI on a charcoal-first dark theme and warm parchment light theme with flat utility geometry, locally bundled Fraunces + DM Sans fonts (no external requests), inline SVG icons, AA contrast tokens, and reduced-motion support.
- Add the mark-tile header with grouped popover menu, compact summary line, flat sticky Library toolbar, URL-persisted search/filters/sort/browse state, `/` search focus, and `Esc` clear behavior.
- Redesign the Library catalog with an open book grid, typographic no-cover placeholders, a dense catalog-table List view, and per-book copy availability counts from `/v1/books`.
- Redesign the Book detail sheet with a flat 3px shell, metadata grid, hairline copy rows, dot + text statuses (including overdue), primary Check out/Return actions, quieter secondary actions, and restyled history/edit/refresh/conflict/cover workflows.
- Restyle Active loans, Owner settings, Manage copies, and Scan sheets with flat rows/grids, left-rule feedback banners, a square scan frame with corner marks and brass scan line, and consistent loading/error/empty states.
- Redesign Add Book as a hairline-separated split cataloging workspace with a sticky desktop copy panel, mobile sticky save bar, inline location creation, and typographic metadata preview; restyle Locations as compact table rows with an inline desktop add form.
- Add final v0.4.0 UI QA coverage including mobile 40px touch targets, keyboard/focus checks, and design-system contracts.

## 0.3.0

- Expose `is_overdue` on loan API responses, computed consistently with the summary overdue count.
- Add an admin-only **Active loans** sheet in the Library with overdue-first sorting, borrower/location details, inline-confirmed return actions, loading/error/empty states, and automatic Library/summary refresh after returns.
- Improve sheet accessibility with focus trapping, Escape/backdrop closing, trigger focus restoration, and accessible dialog labels.
- Replace the browser confirm prompt for bulk copy removal with an inline confirmation panel; keep explicit copy-removal confirmation in book details.
- Make the header summary distinguish books and copies and include active/overdue loan counts.
- Add loading/error/retry handling for Manage locations.
- Adopt the issue/branch/PR workflow and PR policy checks, and ignore local `.opencode/` workspace files.

## 0.2.0

- Fix guest access policy so `checkout_only` guests can load browse/filter data, resolve ISBNs, and complete checkout/return flows while admin mutations remain blocked.
- Add CI workflows for lint, tests, and JavaScript syntax checks, and gate image publishing on passing checks.
- Enforce version consistency across `app/version.py`, the add-on config, `pyproject.toml`, and `uv.lock`.
- Add migration tests for fresh databases and upgrades from earlier schema revisions with seeded data.
- Remove unused legacy frontend pages and scripts while keeping `/browse`, `/checkout`, and `/return` as Library URL aliases.

## 0.1.46

- Fix the metadata conflict review UI: radio buttons no longer inherit full-width form input styles, and each provider option is now a readable card with the value in a full-width text column and the source label stacked below.

## 0.1.45

- Rename the default Library browse mode button to **Title** (Title / Authors / Genres).

## 0.1.44

- Add Browse modes in the Library: Library (default), Authors, and Genres, with counts and search within each mode; selecting an author/genre returns to the Library filtered to it.
- Make the Library search/filter/control panel sticky while scrolling.
- Show active-filter chips for search, location, availability, owner, author, genre, and series, each individually clearable.
- Add exact author filtering (`GET /v1/books?author=...`), `GET /v1/authors`, and `GET /v1/genres/summary`.
## 0.1.43

- Add Grid/List view switching with Compact, Comfortable, and Expanded density levels per view, persisted in the browser.
- Add a result count and cover placeholders; Expanded views show a clamped book description.
## 0.1.42

- Add field-level metadata conflict review: when providers disagree, Add Book and Refresh metadata show provider-labeled alternatives for title, subtitle, series, authors, publisher, year, and description.
- Discover household owners from Home Assistant person entities via the Supervisor Core API (add-on now requests `homeassistant_api`), merged with configured `household_members`.
## 0.1.41

- Collect cover images from all metadata providers and return them as ordered cover candidates.
- Add a cover picker to Add Book and the Refresh metadata preview so the cover matching the physical copy can be selected before saving.
## 0.1.40

- Split duplicated subtitles out of titles (e.g. “Flatland: A Romance of Many Dimensions” → title “Flatland”, subtitle “A Romance of Many Dimensions”) instead of dropping the subtitle.
- Reject publisher imprint/collection names (e.g. “Dover Thrift Editions”) as series values.
## 0.1.39

- Remove Series from the Library filter dropdown; series filtering now applies only when clicking a series in a book’s detail sheet.
- Show the active series as a clearable chip, and clear other filters when following an author or series link.
## 0.1.38

- Fix the series link in book details: ensure the series option exists in the filter dropdown, apply the filter, and open the filters panel so the active series filter is visible.
- Reload series options after metadata edits, refreshes, and copy removals.
- Match series filter values by normalized name so spelling variants (e.g. “Legacy of Orïsha” vs “The Orisha Legacy”) return all books in the series.
## 0.1.37

- Style author and series links in the book detail sheet as plain inline text (accent color, underline on hover) instead of button-looking controls.
## 0.1.36

- Prefer an accepted description from the primary provider instead of a higher-scoring shorter description from a lower-priority provider.
- Clear subtitles that are just a variant of the series name (e.g. “The Orisha Legacy” for “Legacy of Orïsha”).
- Normalize book descriptions to NFC and repair common mojibake on API create/edit.
## 0.1.35

- Keep the full provider description instead of truncating it to a fixed sentence/character limit (explicit limits remain available for callers that want them).
- Normalize description text to NFC and repair common UTF-8 mojibake so diacritics like “Zélie” are preserved correctly.
## 0.1.34

- Change global metadata priority so Hardcover (when configured) is primary, ahead of Google Books, with the remaining providers unchanged.
## 0.1.33

- Merge series metadata with dedicated priority (Hardcover → Open Library → other direct → parsed subtitle) instead of dropping lower-priority series when Google Books is primary.
- Parse series-like subtitles (`Book One of the Stormlight Archive`, `Wayfarers, #1`, `The Empyrean (#1)`, etc.) into series fields and strip that text from the subtitle.
## 0.1.32

- Add book series metadata (`series_name`, `series_position`) with migration, provider extraction (Open Library, Hardcover), Add/Edit fields, and refresh preview.
- Add Library series filter and Series sort; series name/position appears in lower-contrast italic text above card titles.
- Clicking a book’s series or an author in the detail sheet filters the Library to that series or author.
## 0.1.31

- Add optional Hardcover GraphQL metadata provider using a personal API token (`hardcover_api_token` add-on option / `BIBLIOMIA_HARDCOVER_API_TOKEN`).
- Hardcover is used for ISBN lookups when configured, after Google Books and before Open Library in field priority.
## 0.1.30

- Add a book-level Reference only flag (never allow checkout), configurable when adding a book or via Edit Details.
- Block checkout API/UI for reference-only books; checked-out copies can still be returned.
## 0.1.29

- Allow adding books/copies without an ISBN, with a dedicated “Enter book manually (no ISBN)” action on Add Book.
- Copy creation now accepts an optional ISBN; books without an ISBN have no book identifier and skip provider metadata refresh.
## 0.1.28

- Add manual title/author metadata search endpoint (`GET /v1/books/search`) across Google Books, Open Library, Library of Congress, and OpenAlex.
- Add a “Search by title or author” panel on Add Book; results can populate the book details form directly.
## 0.1.27

- Add free metadata fallback providers: Library of Congress, Wikidata/Wikipedia (summary), and OpenAlex.
- Query all metadata providers in parallel with field fallback by priority and description candidate scoring across providers.
## 0.1.26

- Improve summary scoring to avoid false-positive rejections on authorial wording, “critically acclaimed”, sales figures, and long descriptive summaries; strip catalog boilerplate such as “Contained in” links before scoring.
- Allow descriptions up to about 5 sentences (up to ~1000 characters) instead of truncating to 3.
- Show a metadata refresh warning when all provider descriptions are rejected as reviews/marketing copy.
## 0.1.25

- Score description candidates from Google Books and Open Library edition/work and select a summary-like description, rejecting reviews, commentary, first-person opinions, links, and edition/marketing copy.
## 0.1.24

- Store and display only the 4-digit publication year in book metadata instead of full publication dates.
## 0.1.23

- Add a “Create new location…” option to the Add Book location dropdown, with inline name/optional code fields that create and select the new location immediately.
## 0.1.22

- Rework photo barcode capture for speed and reliability: decode directly from canvas ImageData with native BarcodeDetector then vendored zxing-wasm (no more repeated blob/Html5Qrcode round-trips).
- Downscale once, try direct wasm decode first, then prioritized color-normalized, binarized, and barcode-band ROI variants with a 5-second total budget.
- Add per-attempt timings to Scan diagnostics.
## 0.1.21

- Improve photo barcode decoding for color-tinted/flat-contrast photos with max-color-channel and luminance histogram-stretched variants, including stretched barcode-band crops.
## 0.1.20

- Pull the Docker Buildx/BuildKit image from the GCR mirror so image publishes don’t fail from Docker Hub rate limits.
- Includes the 0.1.19 photo barcode decoding improvements (Otsu-binarized variants and auto-detected barcode band crops).
## 0.1.19

- Improve photo-capture barcode decoding for phones/WebViews without native BarcodeDetector: retry with Otsu-binarized image variants and auto-detected horizontal barcode band crops.
## 0.1.18

- Scan ISBNs using EAN-13 first and ignore short non-ISBN add-on/price barcodes (e.g. 5-digit codes) while continuing live scanning.
- Photo capture decode now skips non-ISBN results and shows a clearer message when only a shorter add-on barcode is detected.
- Scanner errors, hints, and progress messages now appear inside the Scan book sheet instead of the Library banner below the search bar.
- Track ignored/rejected barcodes in scan diagnostics.
## 0.1.17

- Use Google Books as the primary metadata provider with Open Library as fallback, filling missing fields from Open Library when available.
- Clean and shorten provider descriptions to a 2-3 sentence summary; prefer Google Books description, then Open Library edition/work description.
- Simplify Library cards to show only cover, title, author, and year.
- Genre filter now only lists genres that have books in the library; Add/Edit suggestions still include the canonical vocabulary.
## 0.1.16

- Sort Library by author surname instead of first name, including "Last, First" names and surname particles such as "Le Guin".
## 0.1.15

- Normalize provider genres against a curated canonical genre vocabulary; filter Open Library noise, foreign-language subjects, duplicates, and non-genre tags.
- Query Google Books in parallel with Open Library and use its cleaner categories to enrich genres even when Open Library has a match.
- Keep custom admin-entered genres, with canonical genre suggestions in Add/Edit forms.
- Add an admin "Clean genres" action (POST /v1/books/normalize-genres) to normalize existing book genres.
## 0.1.14

- Add a per-copy History action showing checkout/return timeline (borrower, dates, notes).
- Add admin Manage copies sheet with copy selection to bulk move to a location or bulk remove; checked-out copies are skipped for removal and removing a book's last copy deletes the book record.
## 0.1.13

- Smarter duplicate handling: existing-ISBN lookups show existing copies with a View in Library link; new ISBNs warn about possible duplicates by matching title/author.
- Add admin Edit details and Refresh metadata (preview then apply) in the book detail sheet, including genres.
- Support opening a specific book in the Library via `?book=<id>`.
- Fix the Library genre/sort controls added in 0.1.11 so they are wired to the API.
## 0.1.12

- Improve plain-HTTP photo scanning with retry passes (downscale, grayscale/contrast, rotated variants).
- Add scan diagnostics (secure context, camera APIs, permission, mode, decode attempts, last error/value) with a Copy diagnostics button.
## 0.1.11

- Add Library sorting: Title, Author, Recently added, and Recent activity.
- Add genre/subject metadata: stored on books, editable when adding, shown on cards/details, searchable, and filterable in the Library.
- Pull genres from Google Books categories and Open Library subjects during metadata lookup.
## 0.1.10

- Fix missing spacing between copy action buttons (Check out / Move / Remove) in the book detail sheet.
## 0.1.9

- Remove the "Add another copy" button from the book detail sheet.
- Add admin-only controls to move a copy to a different location from the book detail sheet.
- Add admin-only copy removal. Removing a checked-out copy is blocked; removing the last copy also deletes the book record.
## 0.1.8

- Stop Home Assistant's app/browser from caching old UI files: all responses now send no-store cache headers.
- Inject the running version into every page; open the header menu to see `Bibliomia v0.1.8`.
- Add version to `/health` and `/v1/access`, and log it at startup, so an old container is easy to spot.
- Asset URLs now use the running version automatically instead of a hand-maintained query string.
- Remove the advertised `armv7` architecture because published images only cover `amd64` and `aarch64`.
## 0.1.7

- Fix Library not showing books when the browser restores an old search/filter value.
- Reset filters on Library load and make the UI tolerant of missing filter elements.
- Cache-bust static assets so HA app/browser caches pick up the current UI immediately.
## 0.1.6

- Replace the available/checked-out header counts with the total number of books in the library.
- Simplify Library filters to location, availability, and owner; remove publisher/year filters.
- Remove the "Your household library" header text and add spacing between search and book cards.
- Add a required owner dropdown populated from configured `household_members` when adding a book; owner is also a Library filter.
## 0.1.5

- Capability-based access split: guests can browse/checkout/return; add-copy and location management are admin (HA ingress) only.
- UI renders nav/actions from access capabilities (layout can change without reworking permissions).

## 0.1.4

- Add dark/light theme with toggle; default to dark and auto-detect HA theme when embedded in ingress.

## 0.1.3

- Restyle web UI to be more visually consistent with Home Assistant (colors, typography, cards, tabs, mobile spacing).

## 0.1.2

- Single scan button: uses live camera stream on HTTPS, falls back to photo-capture barcode decode on plain HTTP (no HTTPS required).

## 0.1.1

- Add Locations management UI (add/deactivate locations from the sidebar app).
- Improve camera-scan messaging when HTTPS secure context is unavailable.

## 0.1.0

- Initial Home Assistant add-on packaging.
- Ingress sidebar panel.
- Optional LAN guest checkout/return port with manual entry.
