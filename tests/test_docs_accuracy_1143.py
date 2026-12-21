"""1.14.3: docstrings and README must name things that exist."""
import re
from pathlib import Path

import fotohub
from fotohub import exceptions

ROOT = Path(__file__).resolve().parent.parent


def test_every_error_class_named_in_client_docstrings_exists():
    src = (ROOT / "fotohub" / "client.py").read_text()
    named = set(re.findall(r"^\s+([A-Z][A-Za-z]+Error):", src, flags=re.M))
    missing = {n for n in named if not hasattr(exceptions, n) and not hasattr(fotohub, n) and not hasattr(__builtins__, n) and n not in dir(__import__("builtins"))}
    assert not missing, f"docstrings name error classes that do not exist: {missing}"


def test_get_3d_status_docstring_names_the_real_error():
    doc = fotohub.FotoHub.get_3d_status.__doc__
    assert "NotFoundError" not in doc
    assert "FotoHubError" in doc and "404" in doc


def test_readme_reports_cost_usd_not_credits_used():
    readme = (ROOT / "README.md").read_text()
    body = readme.split("## Changelog")[0]
    assert "usd_charged" not in body
    assert not re.search(r"""\[['"]credits_used['"]\]""", body)
    assert "cost_usd" in body


def test_version_is_1_14_3():
    assert fotohub.__version__ == "1.14.3"
