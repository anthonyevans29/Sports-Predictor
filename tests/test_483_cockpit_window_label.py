"""THE COCKPIT'S NEXT-24H MODEL LABEL (ARCHITECT 2026-11-23 18:36 ET, addendum 483 item 5(a), verbatim, in part):
"LABELLED, in ONE follow-up PR, money-path, ... each label read from the registry (certification_of, as #1104 and
closing read it): ... the Cockpit's Next-24h table". The Cockpit reads no registry (F1c): the word is the window card's
model.certification, written by window.py from registry.certification_of (addendum 473 item 3; #1104). The Model cell
prints nothing when certified (byte for byte as before), " (uncertified)" when uncertified, and " (certification not
read)" for anything else (law 4); a row with no model block is unchanged. windowCertLabel and windowRows are lifted
out of tools/cockpit.html and run in node; nothing under data/ is opened."""
import json
import os
import re
import shutil
import subprocess

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

NEEDS_NODE = pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")


def _cockpit():
    return open(os.path.join(ROOT, "tools", "cockpit.html"), encoding="utf-8").read()


def _fn(html, name):
    m = re.search(r"^function " + name + r"\(.*?^\}", html, re.S | re.M)
    assert m, name
    return m.group(0)


def _node(tmp_path, body):
    html = _cockpit()
    js = "\n".join([_fn(html, "windowCertLabel"), _fn(html, "windowRows"), body])
    f = tmp_path / "w.js"
    f.write_text(js, encoding="utf-8")
    return json.loads(subprocess.run(["node", str(f)], capture_output=True, text=True, check=True).stdout)


def _model(**extra):
    return {"top_pick": "HOME", "top_pick_prob": 0.77, "tier": "strong", **extra}


# What the Model cell printed before this PR for the same model block: the certified (and unlabelled) baseline.
BEFORE = "HOME 77.0%"


def test_the_model_cell_calls_the_label_and_the_sport_cell_is_unchanged():
    html = _cockpit()
    rows = _fn(html, "windowRows")
    assert ('model:m&&m.top_pick_prob!=null?`${pick} ${(m.top_pick_prob*100).toFixed(1)}%${windowCertLabel(m)}`:"—",'
            in rows)
    # tests/test_ncaa_delineation.py's pin on the Sport cell stays as it is
    assert 'String(r.f.family||r.f.sport||"").toUpperCase())} · ${esc(r.f.competition)}' in _fn(html, "renderWindow")
    lab = _fn(html, "windowCertLabel")
    assert "addendum 483 item 5(a)" in _cockpit().split("function windowCertLabel(")[0][-1200:]
    assert "registry" not in re.sub(r"//.*", "", lab)                       # the card's word; the page reads no registry


@NEEDS_NODE
def test_window_cert_label_every_state(tmp_path):
    cases = {
        "certified": _model(certification="certified"),
        "uncertified": _model(certification="uncertified"),
        "unread": _model(certification="unread"),
        "absent": _model(),
        "null": _model(certification=None),
        "number": _model(certification=1),
        "object": _model(certification={"state": "certified"}),
        "upper": _model(certification="CERTIFIED"),
    }
    out = _node(tmp_path, "const C=" + json.dumps(cases) + ";"
                "const o={};for(const k in C) o[k]=windowCertLabel(C[k]);"
                "o.nomodel=windowCertLabel(null);o.undef=windowCertLabel(undefined);"
                "console.log(JSON.stringify(o));")
    assert out == {
        "certified": "",
        "uncertified": " (uncertified)",
        "unread": " (certification not read)",
        "absent": " (certification not read)",
        "null": " (certification not read)",
        "number": " (certification not read)",
        "object": " (certification not read)",
        "upper": " (certification not read)",
        "nomodel": "",
        "undef": "",
    }


@NEEDS_NODE
def test_the_model_cell_in_every_state(tmp_path):
    fixtures = [
        {"family": "NFL", "model": _model(certification="uncertified")},
        {"family": "SOCCER", "model": _model(certification="certified")},
        {"family": "MLB", "model": _model(certification="unread")},
        {"family": "NFL", "model": _model()},                                       # a card written before 473
        {"family": "NFL", "model": _model(certification=7)},                        # a non-string
        {"family": "NHL", "model": None},                                           # market-only: no model block
        {"family": "NFL", "model": {"top_pick": "HOME", "top_pick_prob": None, "certification": "uncertified"}},
    ]
    out = _node(tmp_path, "const rows=windowRows({fixtures:" + json.dumps(fixtures) + "});"
                "console.log(JSON.stringify(rows.map(r=>[r.model,r.engine])));")
    assert [c for c, _ in out] == [
        "HOME 77.0% (uncertified)",
        BEFORE,                                                                     # certified: byte for byte
        "HOME 77.0% (certification not read)",
        "HOME 77.0% (certification not read)",
        "HOME 77.0% (certification not read)",
        "—",
        "—",                                                                        # no probability: the dash, as before
    ]
    assert [e for _, e in out] == ["market-only"] * 7                               # the Engine column is untouched


@NEEDS_NODE
def test_a_certified_cell_equals_the_pre_change_template(tmp_path):
    """The certified cell is the old template's own output: the pre-change expression, run beside the new one."""
    out = _node(tmp_path, "const m={top_pick:'AWAY',top_pick_prob:0.4567,certification:'certified'}, pick=m.top_pick;"
                "const old=`${pick} ${(m.top_pick_prob*100).toFixed(1)}%`;"
                "const now=windowRows({fixtures:[{model:m}]})[0].model;"
                "console.log(JSON.stringify([old,now]));")
    assert out[0] == out[1] == "AWAY 45.7%"
