"""What the tests of the Cockpit's two reader's views share (#1266; ARCHITECT addendum 646 item 4, ruled point by point
by addendum 834 item 3): the words those views never print, the text a reader is shown, and node.

834 item 3(25): "THE WORDS TEST MUST BIND ... RULED: the two views' tests fail, and do not skip, where CI is set and node
is missing." Outside CI a machine without node skips them and says so."""
import json
import os
import re
import shutil
import subprocess
from html.parser import HTMLParser

import pytest

# 646 item 4's list, with the two the ruling adds: "pp is banned on these two views. The word is points" (834 item 3(24))
BANNED = ("desk", "call", "calls", "tier", "edge", "floor", "fair", "de-vig", "de-vigged", "devig", "devigged", "overround",
          "clv", "shadow", "candidate", "cohort", "gate", "slate", "closing", "pp")
BANNED_CASE = ("PASS", "PLAY", "LADDER", "VENUE")
GLOSS = "a market where people trade on the result"
SHOWN_ATTRS = ("title", "aria-label", "placeholder", "alt", "data-l")


class _Shown(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out = []

    def handle_starttag(self, tag, attrs):
        self.out.append(" ")
        self.out += [f" {v} " for k, v in attrs if k in SHOWN_ATTRS and v]

    def handle_endtag(self, tag):
        self.out.append(" ")

    def handle_data(self, data):
        self.out.append(data)


def shown(markup: str) -> str:
    """Every word a reader can meet in the markup: its text and the attributes a browser shows or speaks."""
    p = _Shown()
    p.feed(markup)
    p.close()
    return re.sub(r" (?=[.,;](?:\s|$))", "", re.sub(r"\s+", " ", "".join(p.out))).strip()


def offences(text: str) -> list:
    """The banned words in a text, a money sign, and any token that is a name of the code."""
    out = [w for w in BANNED if re.search(rf"(?<![\w-]){re.escape(w)}(?![\w-])", text, re.I)]
    out += [w for w in BANNED_CASE if re.search(rf"\b{w}\b", text)]
    out += re.findall(r"\b[A-Za-z0-9]+_[A-Za-z0-9_]+\b", text) + re.findall(r"\$", text)
    return out + re.findall(r"\b(?:undefined|null|NaN|Infinity)\b|\[object", text)


def node(env=None, which=shutil.which) -> str:
    env = os.environ if env is None else env
    path = which("node")
    if path is None:
        (pytest.fail if env.get("CI") else pytest.skip)("node is not installed, so the view's words were not read")
    return path


def run_node(tmp_path, js: str):
    f = tmp_path / "view.js"
    f.write_text(js, encoding="utf-8")
    r = subprocess.run([node(), str(f)], capture_output=True, text=True, encoding="utf-8", timeout=120)
    assert r.returncode == 0, r.stderr[-3000:]
    return json.loads(r.stdout)
