import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.version import APP_VERSION


def _app_with_temp_db(settings, db_path):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    from app.db.base import Base
    from app.db.session import get_db
    from app.main import create_app as make_app

    engine = create_engine(
        f"sqlite:///{db_path}", connect_args={"check_same_thread": False}
    )
    Base.metadata.create_all(bind=engine)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    app = make_app(settings)

    def override_db():
        with factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_db
    return app


@pytest.fixture
def app_client(tmp_path) -> TestClient:
    from app.core.settings import Settings

    app = _app_with_temp_db(Settings(database_url=f"sqlite:///{tmp_path / 'web.db'}"), tmp_path / "web.db")
    with TestClient(app) as test_client:
        yield test_client


def test_index_page_served(app_client: TestClient) -> None:
    response = app_client.get("/")

    assert response.status_code == 200
    assert "Bibliomia" in response.text
    assert "scan" in response.text.lower()
    assert "Your household library" not in response.text
    assert f"static/library.js?v={APP_VERSION}" in response.text
    assert f"static/vendor/zxing-wasm-reader.js?v={APP_VERSION}" in response.text
    assert f'rel="icon" type="image/png" sizes="64x64" href="static/favicon.png?v={APP_VERSION}"' in response.text
    assert f'rel="apple-touch-icon" href="static/apple-touch-icon.png?v={APP_VERSION}"' in response.text
    assert f'content="{APP_VERSION}"' in response.text
    assert f"Bibliomia v{APP_VERSION}" in response.text
    assert "no-store" in response.headers["cache-control"]


def test_no_store_headers_on_pages_and_static(app_client: TestClient) -> None:
    for path in ("/", "/add", "/browse", "/static/library.js", "/v1/access"):
        response = app_client.get(path)
        assert response.status_code == 200, path
        assert "no-store" in response.headers["cache-control"], path


def test_access_reports_running_version(app_client: TestClient) -> None:
    response = app_client.get("/v1/access")

    assert response.status_code == 200
    assert response.json()["version"] == APP_VERSION


def test_legacy_frontend_assets_removed(app_client: TestClient) -> None:
    for path in (
        "/static/app.js",
        "/static/browse.js",
        "/static/checkout.js",
        "/static/return.js",
    ):
        assert app_client.get(path).status_code == 404, path


def test_legacy_library_routes_serve_unified_library(app_client: TestClient) -> None:
    for path in ("/browse", "/checkout", "/return"):
        response = app_client.get(path)
        assert response.status_code == 200, path
        assert 'id="browse-toggle"' in response.text, path
        assert "static/library.js" in response.text, path


def test_style_css_metadata_options_use_scoped_controls_and_grid(app_client: TestClient) -> None:
    css = app_client.get("/static/style.css").text

    assert 'input[type="radio"],\ninput[type="checkbox"]' in css
    assert 'grid-template-columns: 1.25rem minmax(0, 1fr);' in css
    assert '#save-form .metadata-option {' in css


def test_design_system_tokens_fonts_and_flat_geometry(app_client: TestClient) -> None:
    css = app_client.get("/static/style.css").text

    assert '--font-display: "Fraunces"' in css
    assert '--font-ui: "DM Sans"' in css
    assert 'src: url("fonts/fraunces-latin.woff2") format("woff2")' in css
    assert 'src: url("fonts/dm-sans-latin.woff2") format("woff2")' in css
    assert "--bg: #151512;" in css
    assert "--bg: #f4eee2;" in css
    assert "--accent: #d99a4e;" in css
    assert "--accent: #214e43;" in css
    assert "--radius-sm: 2px;" in css
    assert "--radius-lg: 3px;" in css
    assert "#03a9f4" not in css
    assert "border-radius: 999px" not in css
    assert "linear-gradient" not in css
    assert "outline: 2px solid var(--focus);" in css
    assert "@media (prefers-reduced-motion: reduce)" in css


def test_local_fonts_license_and_icon_sprite_served(app_client: TestClient) -> None:
    for font in ("fraunces-latin.woff2", "dm-sans-latin.woff2", "fraunces-latin-ext.woff2", "dm-sans-latin-ext.woff2"):
        response = app_client.get(f"/static/fonts/{font}")
        assert response.status_code == 200, font
        assert response.content[:4] == b"wOF2", font

    for license_file in ("fraunces-OFL.txt", "dm-sans-OFL.txt"):
        response = app_client.get(f"/static/fonts/{license_file}")
        assert response.status_code == 200, license_file
        assert "SIL Open Font License" in response.text

    sprite = app_client.get("/static/icons.svg")
    assert sprite.status_code == 200
    for symbol in (
        "menu",
        "close",
        "sun",
        "moon",
        "search",
        "filter",
        "scan",
        "chevron-down",
        "book",
        "shelf",
        "return",
        "plus",
        "info",
    ):
        assert f'id="icon-{symbol}"' in sprite.text, symbol
    for removed in ("icon-history", "icon-check", "icon-alert", "icon-chevron-left", "icon-chevron-right"):
        assert removed not in sprite.text, removed


def test_pages_use_svg_icons_and_theme_color_meta(app_client: TestClient) -> None:
    for path in ("/", "/add", "/locations"):
        html = app_client.get(path).text
        assert '<meta name="theme-color" content="#151512">' in html, path
        assert "static/icons.svg#icon-menu" in html, path
        assert "☰" not in html, path
        assert "✕" not in html, path
        assert "theme-toggle-label" in html, path

    assert "static/icons.svg#icon-close" in app_client.get("/").text

    theme_js = app_client.get("/static/theme.js").text
    assert 'meta[name="theme-color"]' in theme_js
    assert "#151512" in theme_js
    assert "#f4eee2" in theme_js
    assert 'isDark ? "sun" : "moon"' in theme_js


def test_add_copy_form_present(app_client: TestClient) -> None:
    response = app_client.get("/add")

    assert response.status_code == 200
    assert f'static/favicon.png?v={APP_VERSION}' in response.text
    assert f'static/apple-touch-icon.png?v={APP_VERSION}' in response.text
    assert "Save copy" in response.text
    assert 'id="save-location"' in response.text
    assert 'id="new-location-panel"' in response.text
    assert 'id="new-location-name"' in response.text
    assert 'id="create-location-button"' in response.text
    assert 'id="title-search-form"' in response.text
    assert 'id="title-search-title"' in response.text
    assert 'id="title-search-results"' in response.text
    assert 'id="manual-add-button"' in response.text
    assert 'id="cover-choices"' in response.text
    assert 'id="metadata-review"' in response.text
    assert 'id="metadata-review-options"' in response.text
    assert 'id="book-reference-only"' in response.text
    assert '<select id="save-owner" required></select>' in response.text
    assert 'id="book-title"' in response.text
    assert 'id="book-genres"' in response.text


def test_favicon_and_touch_icons_served(app_client: TestClient) -> None:
    png = app_client.get("/static/favicon.png")
    touch = app_client.get("/static/apple-touch-icon.png")

    assert png.status_code == 200
    assert png.content[:8] == b"\x89PNG\r\n\x1a\n"
    assert touch.status_code == 200
    assert touch.content[:8] == b"\x89PNG\r\n\x1a\n"


def test_brand_asset_dimensions() -> None:
    import struct
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    expected = {
        root / "docs" / "branding" / "social-preview.png": (1280, 640),
        root / "bibliomia-addon" / "icon.png": (250, 250),
        root / "bibliomia-addon" / "logo.png": (250, 100),
        root / "app" / "web" / "static" / "favicon.png": (64, 64),
        root / "app" / "web" / "static" / "apple-touch-icon.png": (180, 180),
    }
    for path, dimensions in expected.items():
        data = path.read_bytes()
        assert data[:8] == b"\x89PNG\r\n\x1a\n", path
        width, height = struct.unpack(">II", data[16:24])
        assert (width, height) == dimensions, path


def _relative_luminance(hex_color: str) -> float:
    value = hex_color.lstrip("#")
    channels = [int(value[i : i + 2], 16) / 255 for i in (0, 2, 4)]

    def linear(channel: float) -> float:
        return channel / 12.92 if channel <= 0.03928 else ((channel + 0.055) / 1.055) ** 2.4

    red, green, blue = (linear(channel) for channel in channels)
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def _contrast_ratio(foreground: str, background: str) -> float:
    high, low = sorted(
        (_relative_luminance(foreground), _relative_luminance(background)), reverse=True
    )
    return (high + 0.05) / (low + 0.05)


def test_v040_final_ui_qa_contracts(app_client: TestClient) -> None:
    css = app_client.get("/static/style.css").text

    assert "--faint: #69655c;" in css
    assert "--faint: #98948a;" in css
    for foreground, background in (
        ("#69655c", "#f4eee2"),
        ("#69655c", "#fffbf3"),
        ("#98948a", "#151512"),
        ("#98948a", "#1d1d19"),
        ("#b3afa2", "#1d1d19"),
        ("#5f6a62", "#fffbf3"),
        ("#1e2a28", "#d99a4e"),
        ("#f7f0df", "#214e43"),
    ):
        assert _contrast_ratio(foreground, background) >= 4.5, (foreground, background)

    assert "#03a9f4" not in css
    assert "#0288d1" not in css
    assert "border-radius: 999px" not in css
    assert "linear-gradient" not in css
    assert ".detail-series .inline-link" in css
    assert ".metadata-review > summary" in css
    assert (
        'input:not([type="checkbox"]):not([type="radio"]):not([type="hidden"]),\n'
        "  select,\n"
        "  textarea {\n"
        "    min-height: 40px;"
    ) in css

    for path in (
        "/",
        "/add",
        "/locations",
        "/static/style.css",
        "/static/common.js",
        "/static/library.js",
        "/static/add.js",
        "/static/locations.js",
        "/static/theme.js",
    ):
        body = app_client.get(path).text
        assert "fonts.googleapis" not in body, path
        assert "http://" not in body, path
        assert "https://" not in body, path
        if path in ("/", "/add", "/locations"):
            assert 'class="panel"' not in body, path
        if path.endswith(".js") or path in ("/", "/add", "/locations"):
            for glyph in ("☰", "✕", "＋", "✎", "→", "←", "×", "✓"):
                assert glyph not in body, (path, glyph)


def test_vendor_scanner_served(app_client: TestClient) -> None:
    response = app_client.get("/static/vendor/html5-qrcode.min.js")

    assert response.status_code == 200


def test_vendor_tesseract_ocr_assets_and_fallback_contracts(app_client: TestClient) -> None:
    for path in (
        "/static/vendor/tesseract.min.js",
        "/static/vendor/tesseract-worker.min.js",
        "/static/vendor/tesseract-core-simd-lstm.wasm.js",
        "/static/vendor/tessdata/eng.traineddata.gz",
    ):
        response = app_client.get(path)
        assert response.status_code == 200, path
        assert response.content, path

    assert app_client.get("/static/vendor/tesseract-core-simd-lstm.wasm.js").content[:200].find(b"TesseractCore") >= 0
    assert app_client.get("/static/vendor/tessdata/eng.traineddata.gz").content[:2] == b"\x1f\x8b"
    for license_file in (
        "/static/vendor/tesseract-LICENSE.md",
        "/static/vendor/tesseract-core-LICENSE.txt",
        "/static/vendor/tessdata/eng-LICENSE.txt",
    ):
        response = app_client.get(license_file)
        assert response.status_code == 200, license_file
        assert "Apache License" in response.text, license_file

    for page in ("/", "/add"):
        html = app_client.get(page).text
        assert 'id="scan-ocr-choices"' in html, page
        assert "tesseract.min.js" not in html, page

    css = app_client.get("/static/style.css").text
    assert ".ocr-choices" in css
    assert ".ocr-choice-button" in css

    js = app_client.get("/static/common.js").text
    assert "extractIsbnCandidates" in js
    assert "isIsbn13Value" in js
    assert "isIsbn10Value" in js
    assert "isIsbnBarcode" in js
    assert "vendor/tesseract.min.js" in js
    assert "vendor/tesseract-worker.min.js" in js
    assert "vendor/tesseract-core-simd-lstm.wasm.js" in js
    assert "vendor/tessdata" in js
    assert "This barcode is not an ISBN" in js
    assert "Looking for the printed ISBN in the image" in js
    assert "Read printed ISBN" in js
    assert "Multiple printed ISBNs found" in js
    assert "OCR_TIMEOUT" in js
    assert "OCR fallback (Tesseract.js)" in js
    assert "OCR attempts" in js
    assert "OCR timings" in js
    assert "OCR raw text" in js
    assert "OCR candidates" in js
    assert "OCR last error" in js
    assert "handleLiveNonIsbn" in js
    assert "focusManualInput" in js
    assert "resumeScanning" in js
    for external in ("cdn.jsdelivr.net/npm/tesseract", "unpkg.com/tesseract", "tessdata.projectnaptha.com"):
        assert external not in js


def test_vendor_zxing_wasm_served(app_client: TestClient) -> None:
    script = app_client.get("/static/vendor/zxing-wasm-reader.js")
    wasm = app_client.get("/static/vendor/zxing_reader.wasm")

    assert script.status_code == 200
    assert "ZXingWASM" in script.text
    assert wasm.status_code == 200
    assert wasm.content[:4] == b"\x00asm"


def test_api_still_routes_under_v1(app_client: TestClient) -> None:
    assert app_client.get("/health").status_code == 200


def test_checkout_page_served(app_client: TestClient) -> None:
    # Legacy route now serves the unified library page.
    response = app_client.get("/checkout")

    assert response.status_code == 200
    assert 'id="scan-open-button"' in response.text
    assert 'id="book-sheet"' in response.text
    assert 'id="scan-diagnostics"' in response.text
    assert 'id="scan-status"' in response.text
    assert 'id="manage-copies-sheet"' in response.text
    assert 'id="manage-copies-list"' in response.text
    assert 'id="manage-copies-open"' in response.text


def test_return_page_served(app_client: TestClient) -> None:
    # Legacy route now serves the unified library page.
    response = app_client.get("/return")

    assert response.status_code == 200
    assert 'id="scan-open-button"' in response.text
    assert 'id="book-sheet"' in response.text


def test_browse_page_served(app_client: TestClient) -> None:
    response = app_client.get("/browse")

    assert response.status_code == 200
    assert 'id="search-input"' in response.text
    assert 'id="filter-location"' in response.text
    assert 'id="filter-availability"' in response.text
    assert 'id="filter-owner"' in response.text
    assert 'id="filter-genre"' in response.text
    assert 'id="sort-by"' in response.text
    assert 'id="filter-series"' not in response.text
    assert 'id="active-filters"' in response.text
    assert 'id="active-loans-open"' in response.text
    assert 'data-requires="can_view_active_loans"' in response.text
    assert 'id="active-loans-sheet"' in response.text
    assert 'id="owner-settings-open"' in response.text
    assert 'data-requires="can_manage_owners"' in response.text
    assert 'id="owner-settings-sheet"' in response.text
    assert 'id="owner-settings-list"' in response.text
    assert 'id="owner-settings-status"' in response.text
    assert 'id="owner-settings-save"' in response.text
    assert 'id="owner-settings-reset"' in response.text
    assert 'id="active-loans-list"' in response.text
    assert 'id="active-loans-status"' in response.text
    assert 'id="manage-remove-confirmation"' in response.text
    assert 'id="manage-remove-confirm-text"' in response.text
    assert 'id="manage-remove-confirm"' in response.text
    assert 'id="manage-remove-cancel"' in response.text
    assert 'role="dialog" aria-modal="true" aria-label="Scan book"' in response.text
    assert 'role="dialog" aria-modal="true" aria-label="Book details"' in response.text
    assert 'role="dialog" aria-modal="true" aria-label="Manage copies"' in response.text
    assert 'role="dialog" aria-modal="true" aria-label="Active loans"' in response.text
    assert 'id="view-toggle"' in response.text
    assert 'id="density-select"' in response.text
    assert 'id="result-count"' in response.text
    assert 'id="browse-toggle"' in response.text
    assert 'data-browse="library" aria-pressed="true">Title</button>' in response.text
    assert 'data-browse="authors"' in response.text
    assert 'data-browse="genres"' in response.text
    assert 'library-controls' in response.text
    assert '<option value="series">Series</option>' in response.text
    assert 'id="filter-publisher"' not in response.text
    assert 'id="filter-year"' not in response.text
    assert 'id="book-sheet"' in response.text


def test_library_shell_header_and_flat_toolbar_markup(app_client: TestClient) -> None:
    html = app_client.get("/").text

    assert 'class="app-header"' in html
    assert 'class="brand"' in html
    assert 'class="brand-mark-img"' in html
    assert 'class="brand-wordmark">Bibliomia</span>' in html
    assert "static/logo.png" not in html
    assert 'id="summary" class="summary-line"' in html
    assert 'id="scan-open-button" class="primary" type="button"' in html
    assert 'href="static/icons.svg#icon-scan"' in html
    assert 'id="header-menu" class="menu header-menu hidden"' in html
    assert html.count('class="menu-section') >= 3
    assert 'id="menu-button"' in html
    assert 'aria-haspopup="true"' in html
    assert 'id="theme-toggle"' in html
    assert 'data-requires="can_add_copy"' in html
    assert 'data-requires="can_manage_locations"' in html
    assert 'data-requires="can_manage_owners"' in html
    assert 'data-requires="can_view_active_loans"' in html
    assert 'data-requires="can_manage_copies"' in html

    assert 'class="panel library-controls"' not in html
    assert 'class="library-controls"' in html
    assert 'id="search-form" class="search-row"' in html
    assert 'class="search-field"' in html
    assert 'href="static/icons.svg#icon-search"' in html
    assert 'class="search-hint"' in html
    assert 'id="filters-toggle"' in html
    assert 'aria-controls="filters-panel"' in html
    assert 'id="filters-panel" class="filters-panel"' in html
    assert 'id="clear-filters"' in html
    assert 'id="active-filters"' in html
    assert 'id="view-toggle"' in html
    assert 'id="density-select"' in html
    assert 'id="result-count"' in html


def test_add_and_locations_share_app_shell_header(app_client: TestClient) -> None:
    for path in ("/add", "/locations"):
        html = app_client.get(path).text
        assert 'class="app-header"' in html, path
        assert 'class="brand-mark-img"' in html, path
        assert 'class="brand-wordmark">Bibliomia</span>' in html, path
        assert 'class="header-summary"' in html, path
        assert 'id="header-menu" class="menu header-menu hidden"' in html, path
        assert "static/logo.png" not in html, path


def test_library_js_served(app_client: TestClient) -> None:
    response = app_client.get("/static/library.js")

    assert response.status_code == 200
    assert "loadBooks" in response.text
    assert "openBookDetail" in response.text
    assert "ownerFilter" in response.text
    assert "genreFilter" in response.text
    assert "activeSeries" in response.text
    assert "renderActiveFilters" in response.text
    assert "cover_candidates" in response.text
    assert "metadata_options" in response.text
    assert "book-card-series" in response.text
    assert "filterBy" in response.text
    assert "publisherFilter" not in response.text
    assert "yearFilter" not in response.text
    assert "resetFilters" in response.text
    assert "Add another copy" not in response.text
    assert "renderMoveForm" in response.text
    assert "renderRemoveForm" in response.text
    assert "renderCopyHistory" in response.text
    assert "loadManageCopies" in response.text
    assert "bulk-move" in response.text
    assert "bulk-delete" in response.text
    assert "bookYear" in response.text
    assert "applyViewMode" in response.text
    assert "DENSITY_STORAGE_PREFIX" in response.text
    assert "book-card-description" in response.text
    assert "loadAuthorsBrowse" in response.text
    assert "loadGenresBrowse" in response.text
    assert "switchToLibrary" in response.text
    assert "setResultCount" in response.text
    assert "Reference only" in response.text
    assert "showScanError" in response.text
    assert "ownerOptions" in response.text
    assert "loadActiveLoans" in response.text
    assert "renderActiveLoans" in response.text
    assert "active-loans-sheet" in response.text
    assert "is_overdue" in response.text
    assert "formatLoanDate" in response.text
    assert "showManageRemoveConfirmation" in response.text
    assert "manage-remove-confirmation" in response.text
    assert "loadOwnerSettings" in response.text
    assert "renderOwnerSettings" in response.text
    assert "owner-settings-sheet" in response.text
    assert "v1/owner-settings" in response.text
    assert "window.confirm" not in response.text
    assert "statusId: \"scan-status\"" in response.text
    assert "buildStateParams" in response.text
    assert "syncUrlState" in response.text
    assert "applyStateToControls" in response.text
    assert "popstate" in response.text
    assert "history.pushState" in response.text
    assert "history.replaceState" in response.text
    assert "filters-toggle" in response.text
    assert "filters-panel" in response.text
    assert 'e.key === "/"' in response.text
    assert 'e.key === "Escape"' in response.text


def test_library_grid_list_and_placeholder_contracts(app_client: TestClient) -> None:
    css = app_client.get("/static/style.css").text
    card_block = css.split(".book-card {", 1)[1].split("}", 1)[0]

    assert "background: transparent;" in card_block
    assert "border: 0;" in card_block
    assert "border: 1px solid" not in card_block
    assert "align-items: stretch;" in card_block
    assert "justify-content: flex-start;" in card_block
    assert ".book-list-header" in css
    assert ".view-list .book-card" in css
    assert ".book-status-dot" in css
    assert ".book-cover-placeholder::before" in css
    assert ".cover-placeholder-title" in css
    assert ".state-message" in css
    assert "linear-gradient" not in css

    js = app_client.get("/static/library.js").text
    assert "bookListHeader" in js
    assert "bookCoverPlaceholder" in js
    assert "bookAvailability" in js
    assert "cover-placeholder-inner" in js
    assert "cover-placeholder-title" in js
    assert "cover-placeholder-mark" in js
    assert "book-status-dot" in js
    assert "available_copies" in js
    assert "checked_out_copies" in js
    assert "total_copies" in js
    assert "Reference only" in js
    assert "renderStateMessage" in js
    assert "Loading books..." in js


def test_legacy_cleanup_removed_dead_ui_and_styles(app_client: TestClient) -> None:
    html = app_client.get("/").text
    css = app_client.get("/static/style.css").text
    library_js = app_client.get("/static/library.js").text
    common_js = app_client.get("/static/common.js").text

    assert "Clean genres" not in html
    assert "normalize-genres" not in html
    assert "normalize-genres" not in library_js
    assert app_client.post("/v1/books/normalize-genres").status_code in (404, 405)
    assert "/v1/books/normalize-genres" not in app_client.get("/openapi.json").json()["paths"]
    assert "escapeHtml" not in common_js
    assert "isPlausibleIsbnBarcode" not in common_js

    for dead_selector in (
        "\n.heading h2 {",
        "\n.cover {",
        "\n.authors {",
        "\n.tabs {",
        "\n.tab {",
        "\n.summary {",
        "\n#borrower-section {",
        "\n#borrower-suggestions {",
        "\n.suggestion {",
        "\n#due-section {",
        "\n.all-in {",
        "\n#search-form {",
        "\n.panel {",
    ):
        assert dead_selector not in css, dead_selector
    assert ".search-row { display: flex; gap: 0.45rem; margin: 0 0 1rem; }" in css


def test_pine_palette_contracts(app_client: TestClient) -> None:
    css = app_client.get("/static/style.css").text

    for token in (
        "--pine-tint: #1f332d;",
        "--pine-border: #3c5a4e;",
        "--pine-tint: #e2eee7;",
        "--pine-border: #b9d1c4;",
        "--banner-bg: #1f2e29;",
        "--banner-border: #385549;",
    ):
        assert token in css, token
    assert "--header-bg:" not in css
    assert "--header-border:" not in css
    assert ".app-header .primary" not in css

    header_block = css.split(".app-header {", 1)[1].split("}", 1)[0]
    assert "background: var(--surface);" in header_block
    assert "border-bottom: 1px solid var(--border);" in header_block
    active_segment = css.split('.segmented button[aria-pressed="true"] {', 1)[1].split("}", 1)[0]
    assert "background: var(--pine-tint);" in active_segment
    secondary_hover = css.split(".secondary:hover {", 1)[1].split("}", 1)[0]
    assert "background: var(--pine-tint);" in secondary_hover
    assert "border-color: var(--pine-border);" in secondary_hover

    for foreground, background in (
        ("#1e2a28", "#d99a4e"),
        ("#e4eee8", "#1f332d"),
        ("#d9e6de", "#1f2e29"),
    ):
        assert _contrast_ratio(foreground, background) >= 4.5, (foreground, background)


def test_library_ui_polish_contracts(app_client: TestClient) -> None:
    html = app_client.get("/").text
    css = app_client.get("/static/style.css").text
    js = app_client.get("/static/library.js").text

    assert 'for="density-select"' not in html
    assert "Compactness" not in html
    assert 'id="density-select" aria-label="Display density"' in html

    header_block = css.split(".app-header {", 1)[1].split("}", 1)[0]
    assert "position: sticky;" in header_block
    assert "top: 0;" in header_block
    controls_block = css.split(".library-controls {", 1)[1].split("}", 1)[0]
    assert "position: sticky;" in controls_block
    assert "top: var(--app-header-height);" in controls_block
    assert "z-index: 40;" in controls_block
    assert "--app-header-height: 5.6875rem;" in css
    common_js = app_client.get("/static/common.js").text
    assert "function syncAppHeaderHeight()" in common_js
    assert 'setProperty("--app-header-height"' in common_js
    assert "new ResizeObserver(syncAppHeaderHeight).observe(header)" in common_js

    filter_select_block = css.split(".filter-field select {", 1)[1].split("}", 1)[0]
    assert "background-image: var(--select-chevron);" in filter_select_block
    assert "background-position: right 0.65rem center;" in filter_select_block
    assert "padding: 0.32rem 1.85rem 0.32rem 0.5rem;" in filter_select_block
    assert "appearance: none;" in filter_select_block
    density_select_block = css.split(".view-row > select {", 1)[1].split("}", 1)[0]
    assert "background-image: var(--select-chevron);" in density_select_block
    assert "padding: 0.3rem 1.8rem 0.3rem 0.55rem;" in density_select_block
    assert "appearance: none;" in density_select_block
    assert "--select-chevron:" in css
    assert "html[data-theme=\"dark\"]" in css

    hover_block = css.split(".book-card:hover,", 1)[1].split("}", 1)[0]
    assert "background: transparent;" in hover_block
    assert ".view-list .book-card:hover" in css

    assert "function filterFromDetail(options)" in js
    detail_helper = js.split("function filterFromDetail(options) {", 1)[1].split("}", 1)[0]
    assert 'Bibliomia.closeSheet("book-sheet");' in detail_helper
    assert "filterFromDetail({ series: book.series_name })" in js
    assert "filterFromDetail({ author: author })" in js
    assert 'url.searchParams.delete("book");' in js


def test_all_selects_use_custom_chevron_padding(app_client: TestClient) -> None:
    css = app_client.get("/static/style.css").text

    global_select = css.split("\nselect {", 1)[1].split("}", 1)[0]
    assert "padding-right: 2rem;" in global_select
    assert "background-image: var(--select-chevron);" in global_select
    assert "background-position: right 0.65rem center;" in global_select
    assert "appearance: none;" in global_select
    assert "-webkit-appearance: none;" in global_select

    form_select = css.split(".form-field select {", 1)[1].split("}", 1)[0]
    assert "padding: 0.48rem 1.95rem 0.48rem 0.6rem;" in form_select
    checkout_select = css.split(".checkout-form select {", 1)[1].split("}", 1)[0]
    assert "padding: 0.48rem 1.95rem 0.48rem 0.6rem;" in checkout_select
    assert ".manage-bulk-panel > select { width: 100%; max-width: 380px; }" in css


def test_location_delete_contracts(app_client: TestClient) -> None:
    css = app_client.get("/static/style.css").text
    js = app_client.get("/static/locations.js").text

    assert ".location-actions" in css
    assert ".location-action-area" in css
    assert "location-action-area" in js
    assert "location-delete" in js
    assert "showDeleteLocationConfirm" in js
    assert 'remove.setAttribute("aria-label", "Delete " + location.name);' in js
    assert 'prompt.textContent = \'Delete "' in js
    assert "This cannot be undone." in js
    assert 'confirm.textContent = "Confirm delete";' in js
    assert 'method: "DELETE"' in js
    assert 'showStatus(\'Deleted location "' in js
    assert "loadLocations();" in js
    assert "toggleLocation(location)" in js
    assert "window.confirm" not in js


def test_book_detail_sheet_and_metadata_workflow_contracts(app_client: TestClient) -> None:
    css = app_client.get("/static/style.css").text

    assert ".book-detail-top" in css
    assert "grid-template-columns: 150px minmax(0, 1fr);" in css
    assert ".meta-grid" in css
    assert ".meta-label" in css
    assert ".detail-actions" in css
    assert ".copy-status-dot" in css
    assert "text-transform: uppercase;" in css
    assert ".copy-actions .copy-primary" in css
    assert ".copy-actions .copy-quiet" in css
    assert ".copy-quiet.danger-quiet" in css
    assert ".history-list li::before" in css
    assert ".cover-option.selected" in css
    assert ".metadata-option.selected" in css
    sheet_panel = css.split(".sheet-panel {", 1)[1].split("}", 1)[0]
    assert "border-radius: var(--radius-lg)" in sheet_panel
    assert "border: 1px solid var(--border-strong);" in sheet_panel

    js = app_client.get("/static/library.js").text
    assert "addMetaField" in js
    assert "copyStatusInfo" in js
    assert "copy-status-dot" in js
    assert "meta-grid" in js
    assert "Book cover" in js
    assert "activeLoansByCopy" in js
    assert "detail-actions" in js
    assert "copy-quiet" in js
    assert "danger-quiet" in js
    assert "copy-count" in js
    assert "Borrowed by " in js
    assert "Reference only" in js
    assert 'if (access.role === "admin")' in js
    assert "activeLoansByCopy.get(copy.id)" in js


def test_admin_circulation_scan_and_feedback_contracts(app_client: TestClient) -> None:
    html = app_client.get("/").text
    assert 'class="scan-frame"' in html
    assert 'class="scan-corner scan-corner-tl"' in html
    assert 'class="scan-corner scan-corner-br"' in html
    assert 'class="scan-line"' in html
    assert html.index('class="scan-frame"') < html.index('id="manual-form"')
    assert 'class="manage-bulk-panel"' in html
    assert 'id="manage-remove-selected" type="button" class="danger-quiet"' in html
    assert 'id="manage-remove-confirm" type="button" class="danger-quiet"' in html
    assert 'id="active-loans-summary" class="loans-summary"' in html
    assert 'id="owner-settings-list" class="owner-settings-list"' in html
    assert 'id="owner-settings-note" class="owner-settings-note"' in html
    assert 'class="row sheet-actions"' in html

    css = app_client.get("/static/style.css").text
    banner = css.split(".banner {", 1)[1].split("}", 1)[0]
    assert "border-left: 3px solid var(--accent);" in banner
    assert "border-radius: var(--radius-sm);" in banner
    assert ".banner.error" in css
    assert ".scan-frame" in css
    assert ".scan-corner" in css
    assert "background: var(--brass);" in css
    assert ".manage-copy-row" in css
    assert "border-bottom: 1px solid var(--border);" in css
    assert ".manage-bulk-panel" in css
    assert ".active-loan-row.overdue" in css
    assert "border-left: 2px solid var(--terracotta);" in css
    assert ".overdue-badge::before" in css
    assert ".owner-person-option:has(input:checked)" in css
    assert "accent-color: var(--brass);" in css
    assert ".action-confirmation" in css
    assert ".danger-quiet" in css

    js = app_client.get("/static/library.js").text
    assert "loan-main" in js
    assert "loan-side" in js
    assert "overdue-badge" in js
    assert "manage-copy-title" in js
    assert "manage-copy-meta" in js
    assert "Loading copies..." in js
    assert "Loading active loans..." in js
    assert "Loading owner settings..." in js
    assert "state-message" in js
    assert "loans-summary" in html


def test_add_book_and_locations_split_layout_contracts(app_client: TestClient) -> None:
    add_html = app_client.get("/add").text
    assert 'class="add-main"' in add_html
    assert 'class="add-intro"' in add_html
    assert 'class="page-title">Add a book</h1>' in add_html
    assert 'id="add-layout" class="add-layout"' in add_html
    assert 'class="add-left-content"' in add_html
    assert 'id="save-section" class="hidden add-save-section"' in add_html
    assert 'class="add-copy-panel"' in add_html
    assert 'class="add-book-column"' in add_html
    assert 'class="add-save-bar"' in add_html
    assert 'id="save-bar-status"' in add_html
    assert 'class="add-section find-book-section"' in add_html
    assert 'class="scan-frame add-scan-frame"' in add_html
    assert 'class="scan-corner scan-corner-tl"' in add_html
    assert 'class="scan-line"' in add_html
    assert 'id="title-search-panel" class="add-disclosure"' in add_html
    assert 'class="icon disclosure-icon"' in add_html
    assert 'id="metadata-review" class="metadata-review hidden"' in add_html
    assert 'class="cover-choices hidden span-2"' in add_html
    assert 'class="form-grid"' in add_html
    assert 'class="form-field span-2 checkbox-field"' in add_html
    assert 'class="panel"' not in add_html
    assert 'step-card' not in add_html
    assert 'eyebrow' not in add_html

    loc_html = app_client.get("/locations").text
    assert 'class="locations-main"' in loc_html
    assert 'id="location-form" class="location-form"' in loc_html
    assert 'class="locations-table-head"' in loc_html
    assert 'id="locations-list" class="locations-list"' in loc_html
    assert 'class="panel"' not in loc_html

    css = app_client.get("/static/style.css").text
    assert ".add-layout.split" in css
    assert "grid-template-columns: minmax(0, 1.55fr) minmax(300px, 0.9fr);" in css
    assert "position: sticky;" in css
    assert "body.add-save-open .add-main" in css
    assert "position: fixed;" in css
    assert ".add-scan-frame" in css
    assert ".add-save-bar" in css
    assert ".add-preview-card" in css
    assert ".add-result-item" in css
    copy_panel_block = css.split(".add-copy-panel {", 1)[1].split("}", 1)[0]
    assert "position: sticky;" in copy_panel_block
    assert "top: 6.25rem;" in copy_panel_block
    assert ".location-form" in css
    assert ".locations-table-head" in css
    assert ".location-row" in css
    assert "font-family: ui-monospace, SFMono-Regular, Menlo, monospace;" in css
    assert ".location-status.status-active" in css
    assert ".location-status.status-inactive" in css

    add_js = app_client.get("/static/add.js").text
    assert "setSaveVisible" in add_js
    assert "updateSaveBarStatus" in add_js
    assert "prependResultHeading" in add_js
    assert "add-preview-card" in add_js
    assert "add-result-item" in add_js
    assert "save-bar-status" in add_js
    assert "add-layout" in add_js
    assert 'classList.toggle("split"' in add_js
    assert "bookTitle.focus()" in add_js

    loc_js = app_client.get("/static/locations.js").text
    assert "location-row" in loc_js
    assert "location-name" in loc_js
    assert "location-code" in loc_js
    assert "location-notes" in loc_js
    assert "location-status" in loc_js
    assert "location-action" in loc_js
    assert "state-message" in loc_js


def test_add_book_compact_preview_contracts(app_client: TestClient) -> None:
    css = app_client.get("/static/style.css").text
    add_js = app_client.get("/static/add.js").text

    preview_card = css.split(".add-preview-card {", 1)[1].split("}", 1)[0]
    assert "grid-template-columns: 64px minmax(0, 1fr);" in preview_card
    preview_cover = css.split(".add-preview-cover {", 1)[1].split("}", 1)[0]
    assert "width: 64px;" in preview_cover
    result_description = css.split(".add-result-item .description {", 1)[1].split("}", 1)[0]
    assert "-webkit-line-clamp: 2;" in result_description
    assert "overflow: hidden;" in result_description
    assert ".add-preview-imprint" in css
    assert "preview-meta-grid" not in css
    assert ".add-preview-details .description" not in css

    render_book = add_js.split("function renderBook(data) {", 1)[1].split(
        "function setManualMetadataStatus", 1
    )[0]
    assert "book.description" not in render_book
    assert "book.publisher" in render_book
    assert "book.published_date" in render_book
    assert "data.metadata_options" in render_book
    assert "field to review" in render_book
    assert "fields to review" in render_book
    assert "addPreviewMeta" not in add_js
    assert 'summaryLabel.textContent = conflictFields.size' in add_js
    assert '"Review metadata conflicts (" + conflictFields.size + ")"' in add_js


def test_title_author_metadata_lookup_and_none_conflict_contracts(app_client: TestClient) -> None:
    add_html = app_client.get("/add").text
    assert 'id="manual-metadata-lookup"' in add_html
    assert 'id="manual-metadata-status"' in add_html
    assert 'id="manual-metadata-proposal"' in add_html
    assert "Find metadata using title &amp; author" in add_html

    css = app_client.get("/static/style.css").text
    assert ".metadata-proposal" in css
    assert ".metadata-lookup-row" in css
    assert ".metadata-option-none" in css
    assert ".metadata-lookup-status.is-error" in css

    common_js = app_client.get("/static/common.js").text
    assert "renderFieldOptions(container, options, onSelect, config)" in common_js
    assert "noneLabel" in common_js
    assert "metadata-option-none" in common_js
    assert "onSelect(field, null" in common_js

    add_js = app_client.get("/static/add.js").text
    assert "lookupManualMetadata" in add_js
    assert "v1/books/lookup-metadata" in add_js
    assert "renderManualMetadataProposal" in add_js
    assert "applyManualMetadataToForm" in add_js
    assert "noneLabel: \"Don't include\"" in add_js
    assert "manual-metadata-lookup" in add_js

    library_js = app_client.get("/static/library.js").text
    assert "None (keep current)" in library_js
    assert "selected.series_name = book.series_name || null;" in library_js
    assert "selected.authors = Array.isArray(book.authors) ? book.authors : [];" in library_js


def test_locations_page_served(app_client: TestClient) -> None:
    response = app_client.get("/locations")

    assert response.status_code == 200
    assert 'id="location-form"' in response.text
    assert 'href="./"' in response.text
    assert f'static/favicon.png?v={APP_VERSION}' in response.text
    assert f'static/apple-touch-icon.png?v={APP_VERSION}' in response.text


def test_nav_links_present(app_client: TestClient) -> None:
    response = app_client.get("/")

    assert response.status_code == 200
    assert 'id="scan-open-button"' in response.text
    assert 'href="add"' in response.text
    assert 'href="locations"' in response.text


def test_common_js_served(app_client: TestClient) -> None:
    response = app_client.get("/static/common.js")

    assert response.status_code == 200
    assert "setupScanner" in response.text
    assert "capture" in response.text
    assert "summary-overdue" in response.text
    assert "active loans" in response.text
    assert "decodePhotoFile" in response.text
    assert "decodeWithZXingWasm" in response.text
    assert "decodeWithNativeDetector" in response.text
    assert "can_view_active_loans" in response.text
    assert "can_manage_owners" in response.text
    assert "ownerOptions" in response.text
    assert "sheetReturnFocus" in response.text
    assert "focusFirstInSheet" in response.text
    assert "focusableElements" in response.text
    assert "active_loans" in response.text
    assert "overdue_loans" in response.text
    assert "getDiagnostics" in response.text
    assert "renderCoverChoices" in response.text
    assert "renderFieldOptions" in response.text
    assert "FORMATS_EAN13" in response.text
    assert "non-ISBN barcode" in response.text
    assert "stretchImageData" in response.text
    assert "binarizeImageData" in response.text
    assert "detectBarcodeBands" in response.text
    assert "computeOtsuThreshold" in response.text
    assert "photoDeadline" in response.text
    assert "Attempt timings" in response.text


def test_add_js_served(app_client: TestClient) -> None:
    response = app_client.get("/static/add.js")

    assert response.status_code == 200
    assert "resolveBarcode" in response.text
    assert "populateOwners" in response.text
    assert "ownerOptions" in response.text
    assert "setOwnerDefault" in response.text
    assert "renderCoverChoices" in response.text
    assert "renderMetadataReview" in response.text
    assert "createLocation" in response.text
    assert "NEW_LOCATION_VALUE" in response.text
    assert "v1/locations" in response.text
    assert "renderTitleSearchResults" in response.text
    assert "v1/books/search" in response.text
    assert "manual-add-button" in response.text


def test_locations_js_served(app_client: TestClient) -> None:
    response = app_client.get("/static/locations.js")

    assert response.status_code == 200
    assert "loadLocations" in response.text
    assert "Loading locations" in response.text
    assert "Try again" in response.text
def test_guest_checkout_only_blocks_admin_pages(tmp_path) -> None:
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    from app.core.settings import Settings
    from app.db.base import Base
    from app.db.session import get_db

    db_path = tmp_path / "test.db"
    engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    app = create_app(Settings(database_url=f"sqlite:///{db_path}", guest_access="checkout_only"))

    def override_db():
        with factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_db

    with TestClient(app) as client:
        # Guest: browse/checkout/return allowed
        assert client.get("/checkout").status_code == 200
        assert client.get("/return").status_code == 200
        assert client.get("/browse").status_code == 200
        assert client.get("/health").status_code == 200
        assert client.get("/v1/books").status_code == 200
        access = client.get("/v1/access").json()
        assert access["role"] == "guest"
        assert access["can_manage_locations"] is False
        assert access["can_view_active_loans"] is False
        assert access["can_manage_owners"] is False
        assert access["household_members"] == []
        assert access["default_owner_name"] == ""

        # Guest: admin pages redirect / locations mgmt hidden
        loc = client.get("/locations", follow_redirects=False)
        assert loc.status_code == 302

        # Guest: admin/mutating endpoints blocked (but location read allowed for filters)
        assert client.get("/v1/locations").status_code == 200
        assert client.post("/v1/locations", json={"name": "X", "code": "x"}).status_code == 403
        assert client.post("/v1/copies", json={}).status_code == 403
        assert client.patch("/v1/copies/1", json={"location_id": 1}).status_code == 403
        assert client.delete("/v1/copies/1").status_code == 403
        assert client.patch("/v1/books/1", json={"title": "X"}).status_code == 403
        assert client.post("/v1/books/1/refresh-metadata").status_code == 403
        assert client.post("/v1/copies/bulk-move", json={"copy_ids": [1], "location_id": 1}).status_code == 403
        assert client.post("/v1/copies/bulk-delete", json={"copy_ids": [1]}).status_code == 403
        assert client.get("/v1/owner-settings").status_code == 403
        assert client.put("/v1/owner-settings", json={"entity_ids": []}).status_code == 403
        assert client.delete("/v1/owner-settings").status_code == 403

        # Ingress/admin: full access
        headers = {"X-Ingress-Path": "/api/hassio_ingress/abc"}
        assert client.get("/", headers=headers).status_code == 200
        assert client.get("/locations", headers=headers).status_code == 200
        assert client.get("/v1/locations", headers=headers).status_code == 200
        access = client.get("/v1/access", headers=headers).json()
        assert access["role"] == "admin"
        assert access["can_add_copy"] is True
        assert access["can_manage_locations"] is True
        assert access["can_manage_copies"] is True
        assert access["can_view_active_loans"] is True
        assert access["can_manage_owners"] is True
        assert client.get("/v1/owner-settings", headers=headers).status_code == 200


def test_guest_can_browse_and_circulate_without_admin_access(tmp_path) -> None:
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    from app.core.settings import Settings
    from app.db.base import Base
    from app.db.session import get_db

    db_path = tmp_path / "test.db"
    engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    app = create_app(
        Settings(
            database_url=f"sqlite:///{db_path}",
            guest_access="checkout_only",
            household_members=["Mia"],
        )
    )

    def override_db():
        with factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_db
    admin_headers = {"X-Ingress-Path": "/api/hassio_ingress/abc"}

    with TestClient(app) as client:
        location = client.post(
            "/v1/locations",
            headers=admin_headers,
            json={"name": "Shelf A", "code": "shelf-a"},
        ).json()
        copy = client.post(
            "/v1/copies",
            headers=admin_headers,
            json={
                "isbn": "0-441-47812-3",
                "location_id": location["id"],
                "owner_name": "Mia",
                "book": {
                    "title": "The Left Hand of Darkness",
                    "authors": ["Ursula K. Le Guin"],
                    "genres": ["Science Fiction"],
                    "metadata_source": "manual",
                },
            },
        ).json()
        assert copy["status"] == "available"

        for path in (
            "/",
            "/browse",
            "/checkout",
            "/return",
            "/health",
            "/static/library.js",
            "/v1/access",
            "/v1/books",
            f"/v1/books/{copy['book_id']}",
            f"/v1/copies/{copy['id']}",
            "/v1/genres",
            "/v1/genres/summary",
            "/v1/authors",
            "/v1/series",
            "/v1/locations",
            "/v1/copies",
            "/v1/borrowers",
            "/v1/loans",
            "/v1/loans/active",
            "/v1/summary",
        ):
            assert client.get(path).status_code == 200, path

        assert client.get("/v1/books/search").status_code == 400
        assert client.get("/v1/authors").json() == [
            {"name": "Ursula K. Le Guin", "count": 1}
        ]
        assert client.get("/v1/genres/summary").json() == [
            {"name": "Science Fiction", "count": 1}
        ]

        resolved = client.post("/v1/books/resolve", json={"isbn": "9780441478125"})
        assert resolved.status_code == 200
        assert resolved.json()["found_existing"] is True
        assert len(resolved.json()["existing_copies"]) == 1
        assert client.post("/v1/books/resolve", json={"isbn": "bad"}).status_code == 400

        loan_response = client.post(
            "/v1/loans",
            json={
                "copy_id": copy["id"],
                "borrower": {"display_name": "Guest Reader", "email": "guest@example.com"},
            },
        )
        assert loan_response.status_code == 201, loan_response.text
        loan = loan_response.json()

        active = client.get("/v1/loans/active")
        assert active.status_code == 200
        assert [item["id"] for item in active.json()] == [loan["id"]]

        returned = client.post(f"/v1/loans/{loan['id']}/return", json={})
        assert returned.status_code == 200, returned.text
        assert returned.json()["returned_at"] is not None

        copy_after = client.get(f"/v1/copies/{copy['id']}")
        assert copy_after.status_code == 200
        assert copy_after.json()["status"] == "available"


def test_access_resolves_ha_person_names_then_configured_fallbacks(
    monkeypatch, tmp_path
) -> None:
    from app.core.settings import Settings
    from app.services import ha_members

    monkeypatch.setattr(
        ha_members,
        "_ha_person_entries",
        lambda: [
            ("person.alex", "Alex"),
            ("person.test", "Test"),
            ("person.mia", "Mia"),
        ],
    )
    db_path = tmp_path / "access.db"
    app = _app_with_temp_db(
        Settings(
            database_url=f"sqlite:///{db_path}",
            owner_persons=["person.alex", "Mia"],
            household_members=["Sam", "Mia"],
            default_owner_name="mia",
        ),
        db_path,
    )
    with TestClient(app) as client:
        access = client.get("/v1/access", headers={"X-Ingress-Path": "/"}).json()

    assert access["household_members"] == ["Alex", "Mia", "Sam"]
    assert access["default_owner_name"] == "Mia"


def test_access_default_owner_is_blank_when_not_available(monkeypatch, tmp_path) -> None:
    from app.core.settings import Settings
    from app.services import ha_members

    monkeypatch.setattr(
        ha_members, "_ha_person_entries", lambda: [("person.alex", "Alex")]
    )
    db_path = tmp_path / "access.db"
    app = _app_with_temp_db(
        Settings(
            database_url=f"sqlite:///{db_path}",
            household_members=["Sam"],
            default_owner_name="Unknown Person",
        ),
        db_path,
    )
    with TestClient(app) as client:
        access = client.get("/v1/access", headers={"X-Ingress-Path": "/"}).json()

    assert access["household_members"] == ["Alex", "Sam"]
    assert access["default_owner_name"] == ""


def test_configured_owners_work_when_ha_discovery_is_unavailable(
    monkeypatch, tmp_path
) -> None:
    from app.core.settings import Settings
    from app.services import ha_members

    monkeypatch.setattr(ha_members, "_ha_person_entries", lambda: [])
    db_path = tmp_path / "access.db"
    app = _app_with_temp_db(
        Settings(
            database_url=f"sqlite:///{db_path}",
            household_members=["Alex", "Sam"],
            default_owner_name="Sam",
        ),
        db_path,
    )
    with TestClient(app) as client:
        access = client.get("/v1/access", headers={"X-Ingress-Path": "/"}).json()

    assert access["household_members"] == ["Alex", "Sam"]
    assert access["default_owner_name"] == "Sam"
