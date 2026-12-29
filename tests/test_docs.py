import html
import re
from pathlib import Path

from app.core.settings import Settings

ROOT = Path(__file__).resolve().parents[1]

DOC_FILES = [
    ROOT / "README.md",
    ROOT / "CONTRIBUTING.md",
    ROOT / "AGENTS.md",
    ROOT / "bibliomia-addon" / "DOCS.md",
    ROOT / "bibliomia-addon" / "README.md",
    ROOT / "docs" / "DEVELOPMENT.md",
    ROOT / "docs" / "SPEC.md",
    ROOT / "docs" / "RELEASE_NOTES.md",
    ROOT / "docs" / "DESIGN.md",
    ROOT / "docs" / "branding" / "README.md",
]

MARKDOWN_LINK_RE = re.compile(r"!?\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
HTML_SRC_RE = re.compile(r'src="([^"]+)"')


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


def _doc_text(name: str) -> str:
    return (ROOT / name).read_text(encoding="utf-8")


def _yaml_section_keys(text: str, section: str) -> set[str]:
    keys: set[str] = set()
    in_section = False
    for line in text.splitlines():
        if line == f"{section}:":
            in_section = True
            continue
        if in_section:
            if line and not line.startswith(" "):
                break
            match = re.match(r"^  ([a-z_][a-z0-9_]*):", line)
            if match:
                keys.add(match.group(1))
    return keys


def test_documentation_local_links_and_images_resolve() -> None:
    missing: list[str] = []
    for path in DOC_FILES:
        text = path.read_text(encoding="utf-8")
        targets = MARKDOWN_LINK_RE.findall(text) + HTML_SRC_RE.findall(text)
        for target in targets:
            if target.startswith(("http://", "https://", "mailto:", "#")):
                continue
            clean = target.split("#", 1)[0]
            if not clean:
                continue
            resolved = (path.parent / clean).resolve()
            if not resolved.exists():
                missing.append(f"{path.relative_to(ROOT)} -> {target}")
    assert missing == []


def test_legacy_cleanup_files_removed() -> None:
    assert (ROOT / "entrypoint.sh").is_file()
    assert not (ROOT / "deploy").exists()
    assert not (ROOT / "bibliomia-addon" / "build.yaml").exists()
    dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert "COPY entrypoint.sh /entrypoint.sh" in dockerfile
    assert "deploy/entrypoint.sh" not in dockerfile


def test_addon_options_match_schema_docs_env_and_entrypoint() -> None:
    config = (ROOT / "bibliomia-addon" / "config.yaml").read_text(encoding="utf-8")
    options = _yaml_section_keys(config, "options")
    schema = _yaml_section_keys(config, "schema")
    expected = {
        "default_owner_name",
        "owner_persons",
        "household_members",
        "google_books_api_key",
        "hardcover_api_token",
        "metadata_timeout_seconds",
        "guest_access",
    }
    assert options == expected
    assert schema == expected

    readme = _doc_text("README.md")
    docs = _doc_text("bibliomia-addon/DOCS.md")
    development = _doc_text("docs/DEVELOPMENT.md")
    env_example = _doc_text(".env.example")
    entrypoint = _doc_text("entrypoint.sh")

    for option in sorted(expected):
        env_name = f"BIBLIOMIA_{option.upper()}"
        assert f"`{option}`" in readme, option
        assert f"`{option}`" in docs, option
        assert f"`{env_name}`" in development, env_name
        assert re.search(rf"^{re.escape(env_name)}=", env_example, re.MULTILINE), env_name
        assert f'BIBLIOMIA_{option.upper()}=' in entrypoint, option
        assert f'.get("{option}"' in entrypoint, option


def test_environment_variables_in_settings_match_docs_and_example() -> None:
    expected = {f"BIBLIOMIA_{name.upper()}" for name in Settings.model_fields}
    development = _doc_text("docs/DEVELOPMENT.md")
    documented = set(re.findall(r"^\| `(BIBLIOMIA_[A-Z0-9_]+)` \|", development, re.MULTILINE))
    assert documented == expected

    env_example = _doc_text(".env.example")
    example_vars = set(re.findall(r"^(BIBLIOMIA_[A-Z0-9_]+)=", env_example, re.MULTILINE))
    assert example_vars == expected


def test_addon_store_metadata_and_assets_present() -> None:
    config = (ROOT / "bibliomia-addon" / "config.yaml").read_text(encoding="utf-8")
    for expected_line in (
        "name: Bibliomia",
        "slug: bibliomia",
        "url: https://github.com/miateixeira/bibliomia",
        "ingress: true",
        "homeassistant_api: true",
        "ingress_port: 8000",
        "panel_icon: mdi:bookshelf",
        "panel_title: Bibliomia",
        'image: "ghcr.io/miateixeira/bibliomia"',
        'guest_access: "checkout_only"',
        "metadata_timeout_seconds: 5",
        "guest_access: list(full|checkout_only)",
        "metadata_timeout_seconds: int(1,30)",
    ):
        assert expected_line in config, expected_line
    assert "  - aarch64\n" in config
    assert "  - amd64\n" in config
    assert "  - type: data\n" in config
    assert "    read_only: false\n" in config

    repository = (ROOT / "repository.yaml").read_text(encoding="utf-8")
    assert "name: Bibliomia add-on repository" in repository
    assert "url: https://github.com/miateixeira/bibliomia" in repository

    for asset in (
        "bibliomia-addon/icon.png",
        "bibliomia-addon/logo.png",
        "bibliomia-addon/README.md",
        "bibliomia-addon/DOCS.md",
        "docs/branding/README.md",
    ):
        path = ROOT / asset
        assert path.is_file(), asset
        assert path.stat().st_size > 0, asset


def test_addon_readme_logo_uses_absolute_raw_github_url() -> None:
    readme = _doc_text("bibliomia-addon/README.md")
    expected = (
        "https://raw.githubusercontent.com/miateixeira/bibliomia/main/"
        "bibliomia-addon/logo.png"
    )
    assert f'src="{expected}"' in readme
    assert 'src="logo.png"' not in readme


def test_readme_badges_use_themed_urls_and_kofi_link() -> None:
    readme = _doc_text("README.md")

    expected_badges = (
        'href="https://github.com/miateixeira/bibliomia/actions/workflows/ci.yml"',
        'src="https://img.shields.io/github/actions/workflow/status/'
        'miateixeira/bibliomia/ci.yml?branch=main&amp;style=flat-square&amp;label=CI'
        '&amp;labelColor=151512"',
        'href="https://github.com/miateixeira/bibliomia/releases"',
        'src="https://img.shields.io/github/v/release/miateixeira/bibliomia?'
        'style=flat-square&amp;labelColor=214e43&amp;color=8b5c22"',
        'href="LICENSE"',
        'src="https://img.shields.io/github/license/miateixeira/bibliomia?'
        'style=flat-square&amp;labelColor=a9553b&amp;color=1c3a32"',
        'href="bibliomia-addon/DOCS.md"',
        'src="https://img.shields.io/badge/Home%20Assistant-add--on-214e43?'
        'style=flat-square&amp;labelColor=8b5c22&amp;logo=homeassistant'
        '&amp;logoColor=f7f0df"',
        'href="https://ko-fi.com/niorumia"',
        'src="https://img.shields.io/badge/donate-Ko--fi-1c3a32?'
        'style=flat-square&amp;labelColor=9a432d&amp;logo=kofi'
        '&amp;logoColor=f7f0df"',
    )
    for badge in expected_badges:
        assert badge in readme, badge

    badge_colors: list[str] = []
    for raw_url in re.findall(r'<img src="(https://img\.shields\.io/[^"]+)"', readme):
        url = html.unescape(raw_url)
        label_color = re.search(r"labelColor=([0-9a-fA-F]{6})", url)
        value_color = re.search(r"[?&]color=([0-9a-fA-F]{6})", url)
        if label_color:
            badge_colors.append("#" + label_color.group(1).lower())
        badge_colors.append(
            "#" + value_color.group(1).lower() if value_color else "status-color"
        )
    for left, right in zip(badge_colors, badge_colors[1:], strict=False):
        assert left != right, (left, right)

    for foreground, background in (
        ("#ffffff", "#214e43"),
        ("#ffffff", "#8b5c22"),
        ("#ffffff", "#a9553b"),
        ("#ffffff", "#1c3a32"),
        ("#ffffff", "#9a432d"),
        ("#ffffff", "#151512"),
    ):
        assert _contrast_ratio(foreground, background) >= 4.5, (foreground, background)


def test_launch_prep_docs_and_assets() -> None:
    readme = " ".join(_doc_text("README.md").split())
    docs = " ".join(_doc_text("bibliomia-addon/DOCS.md").split())
    branding = _doc_text("docs/branding/README.md")

    my_link = (
        "https://my.home-assistant.io/redirect/supervisor_add_addon_repository/"
        "?repository_url=https%3A%2F%2Fgithub.com%2Fmiateixeira%2Fbibliomia"
    )
    assert my_link in readme
    assert my_link in docs
    assert "Settings → Apps → Install app" in readme
    assert "Settings → Apps → Install app" in docs
    assert "older versions: **Settings → Add-ons → Add-on Store**" in readme

    assert "## FAQ" in readme
    for question in (
        "Is Bibliomia free and local?",
        "Does it work without internet?",
        "Does it work with Home Assistant Container or a standalone Docker host?",
        "Will updates preserve my library?",
        "Do guests need Home Assistant accounts?",
        "Is scanning or OCR cloud-based?",
    ):
        assert question in readme, question

    assert "docs/screenshots/demo.gif" not in readme
    assert not (ROOT / "docs" / "screenshots" / "demo.gif").exists()
    screenshots = (
        "library-grid.png",
        "book-detail.png",
        "add-book.png",
        "locations.png",
    )
    for name in screenshots:
        assert f"docs/screenshots/{name}" in readme, name
        image = (ROOT / "docs" / "screenshots" / name).read_bytes()
        assert image[:8] == b"\x89PNG\r\n\x1a\n", name
    assert "<table>" in readme
    assert readme.count('width="50%" align="center"') == 4

    assert "docs/branding/social-preview.png" in branding
    assert "1280×640" in branding
    assert "Settings → General → Social preview" in branding


def test_documentation_describes_current_release_and_features() -> None:
    readme = " ".join(_doc_text("README.md").split())
    docs = " ".join(_doc_text("bibliomia-addon/DOCS.md").split())
    development = " ".join(_doc_text("docs/DEVELOPMENT.md").split())
    spec = " ".join(_doc_text("docs/SPEC.md").split())

    assert "Current baseline (v1.0.2)" in spec
    assert "Current baseline (v0.1.46)" not in spec
    assert "Known gaps before 1.0" not in spec

    release_notes = " ".join(_doc_text("docs/RELEASE_NOTES.md").split())
    assert "Bibliomia release notes" in release_notes
    assert "## 1.0.1" in release_notes
    assert "OCR" in release_notes
    assert "Upgrade notes" in release_notes

    for text in (readme, docs, spec):
        assert "OCR" in text
    assert "Find metadata using title & author" in readme
    assert "Find metadata using title & author" in docs
    assert "None (keep current)" in readme
    assert "None (keep current)" in docs
    assert "Commit and push to `main`" not in development
    assert "start-issue.sh" in development
