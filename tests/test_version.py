"""The version number must be the same everywhere."""
import re
import subprocess
import sys
from pathlib import Path

import script_runner as s

ROOT = Path(__file__).resolve().parents[1]


def test_version_is_1_0_0():
    assert s.__version__ == "1.0.0"


def test_the_newest_changelog_release_is_the_current_version():
    text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    headings = re.findall(r"^## \[([^\]]+)\]", text, re.MULTILINE)
    released = [h for h in headings if h.lower() != "unreleased"]
    assert released and released[0] == s.__version__


def test_packaging_reads_the_version_from_the_module():
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert 'version = {attr = "script_runner.__version__"}' in text


def test_version_flag_prints_the_version_without_opening_a_window():
    out = subprocess.run([sys.executable, str(ROOT / "script_runner.py"), "--version"],
                         capture_output=True, text=True, timeout=30)
    assert out.returncode == 0
    assert out.stdout.strip() == f"Shell Script Runner {s.__version__}"
