import re
import tomllib
from pathlib import Path

from app.version import APP_VERSION

ROOT = Path(__file__).resolve().parents[1]


def test_project_versions_are_consistent() -> None:
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert pyproject["project"]["version"] == APP_VERSION

    config_text = (ROOT / "bibliomia-addon" / "config.yaml").read_text(encoding="utf-8")
    config_match = re.search(r'^version:\s*["\']?([^"\'\s]+)', config_text, re.MULTILINE)
    assert config_match is not None
    assert config_match.group(1) == APP_VERSION

    lock = tomllib.loads((ROOT / "uv.lock").read_text(encoding="utf-8"))
    project_packages = [pkg for pkg in lock["package"] if pkg["name"] == "bibliomia"]
    assert len(project_packages) == 1
    assert project_packages[0]["version"] == APP_VERSION
