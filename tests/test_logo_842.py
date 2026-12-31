"""THE LOGO IN TWO HEADERS (ARCHITECT 2026-12-31, addendum 842 item 6(b)): "the Cockpit's header and the admin page's header
carry it, inline ... No page of the Desk's exports changes." The file is the operator's own (848 item 5(a): "USE THE ORIGINAL, NOT
A REDRAWING"), so what a page shows is held to the file, shape by shape."""
import hashlib
import re
from pathlib import Path
from xml.etree import ElementTree

import pytest
from fastapi.testclient import TestClient

from tests.test_match_series_fields import fresh_db  # noqa: F401  (the fixture: an empty throwaway database)

ROOT = Path(__file__).resolve().parents[1]
FILE = (ROOT / "docs" / "assets" / "logo.svg").read_bytes()
SUM = "b670ca7b047a6d224a2284bc4ea2d5b9da06b67fdb3e31d731989e00fadd9d21"


def shapes(svg):
    """The picture alone: its view box and each element with its own attributes, in order."""
    e = ElementTree.fromstring(re.sub(r'\sxmlns="[^"]*"', "", svg))
    return e.get("viewBox"), [(x.tag, dict(x.attrib), x.text) for x in e]


def admin_page():
    from src.web.app import app
    got = TestClient(app, base_url="http://127.0.0.1:8000", client=("127.0.0.1", 50000)).get("/admin")
    assert got.status_code == 200
    return got.text


def cockpit():
    return (ROOT / "tools" / "cockpit.html").read_text(encoding="utf-8")


def test_the_file_is_the_operators_own():
    assert hashlib.sha256(FILE).hexdigest() == SUM and len(FILE) == 647


@pytest.mark.parametrize("read,near", [(cockpit, r"<h1>{}Cockpit "), (admin_page, r"{}\s*<div>\s*<h1[^>]*>Admin</h1>")])
def test_each_header_shows_the_file_itself_inline(fresh_db, read, near):  # noqa: F811
    html = read()
    drawn = re.findall(r"<svg\b.*?</svg>", html, re.S)
    logo = [x for x in drawn if "Sports Predictor</title>" in x]
    assert len(logo) == 1 and shapes(logo[0]) == shapes(FILE.decode())
    assert re.search(near.format(re.escape(logo[0])), html)                              # in the header, before its name
    assert 'role="img"' in logo[0] and "logo.svg" not in re.sub(r"<!--.*?-->", "", html, flags=re.S)      # named, and no file is asked for
