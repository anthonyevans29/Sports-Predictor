"""THE LEDGER (architect 2026-09-29): Issues = state, BACKLOG.md = history, one
Project = order. Pins the fixed taxonomy, the label lint, the PR-title prefix,
"Closes #N" routing, the limitation rule, rule 2 (no closing by hand), the
bootstrap's idempotence and queue order, and the backfill manifest itself:
every item lints clean and its BACKLOG link resolves in git."""
import importlib.util
import json
import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("ledger", ROOT / "scripts" / "ledger.py")
L = importlib.util.module_from_spec(spec)
spec.loader.exec_module(L)
TAX = L.load()
ITEMS = json.loads(L.BACKFILL.read_text())["items"]


def test_taxonomy_is_the_ruled_fixed_set():
    labels = set(L.labels_of(TAX))
    assert {x for x in labels if x.startswith("track:")} == {f"track:{v}" for v in
                                                           ("K", "B", "T", "H", "R", "policy", "model", "ops")}
    assert {x for x in labels if x.startswith("class:")} == {f"class:{v}" for v in (
        "lane", "limitation", "finding", "doctrine", "operator-action", "probe")}
    assert {x for x in labels if x.startswith("sport:")} == {f"sport:{v}" for v in (
        "mlb", "nfl", "ncaa", "nhl", "soccer", "cups", "unl", "all")}
    assert {x for x in labels if x.startswith("size:")} == {"size:S", "size:M", "size:L"}
    assert labels - {x for x in labels if ":" in x} == {"needs-ruling", "needs-operator", "release"}
    assert [m["title"] for m in TAX["milestones"]] == [
        "Cutover ~Oct 8", "Policy v1.2 promotion (30 value shadows)", "Executable-edge ruling (2 wks of ladders)",
        "Offseason decisions (MLB egress/provider)", "NHL reopening (goalie source)",
        "Cup reopening (rotation R-track)", "v1.0.0"]
    assert TAX["project"]["statuses"] == ["Queue", "In progress", "Waiting on condition", "Done"]
    assert "views" not in TAX        # the board has one table and the workflow makes none (addenda 841 item 3(c), 843 item 6)


def test_lint_and_prefix_and_refs():
    ok = ["track:K", "class:lane", "sport:all", "size:M", "needs-ruling"]
    assert L.lint(ok, TAX) == []
    p = L.lint(["track:K", "track:B", "class:lane", "bug"], TAX)
    assert any("track:" in x and "has 2" in x for x in p) and any("`sport:`" in x for x in p)
    assert any("`size:`" in x for x in p) and any("outside the fixed set: bug" in x for x in p)
    assert L.prefix_labels("[K2] exec edge", TAX) == ["track:K"]
    assert L.prefix_labels("[ops] timer", TAX) == ["track:ops"] and L.prefix_labels("MLB PHASE A", TAX) == []
    assert L.closes_refs("Closes #12\nfixes #3\n- resolves: #7\nSee #99") == [3, 7, 12]
    assert L.closes_refs("Ledger: Closes #111, #112 and #90") == [90, 111, 112]      # the PR template form
    # prose never counts (#116's description: "...which closes #111, #112...")
    assert L.closes_refs("After merge I replay #114, which closes #111, #112 and #90.") == []
    assert L.closes_refs("Closes #96. Resolves limitation.") == [96]
    assert L.resolves_limitation("... Resolves limitation #7") and not L.resolves_limitation("Closes #7")


def test_closed_verdicts_limitation_rule_and_rule_2():
    lim = ["class:limitation"]
    assert L.closed_verdict(["class:lane"], {"type": "PullRequest", "body": "Closes #4"}, None)[0] == "done"
    assert L.closed_verdict(lim, {"type": "PullRequest", "body": "Closes #4"}, None)[0] == "reopen"
    assert L.closed_verdict(lim, {"type": "PullRequest", "body": "Closes #4\nResolves limitation"}, None)[0] == "done"
    assert L.closed_verdict(["class:finding"], None, "done, thanks")[0] == "reopen"          # by hand: never
    assert L.closed_verdict(["class:finding"], None, "> ARCHITECT: closed, ruled moot")[0] == "done"


def test_backfill_manifest_lints_clean_and_links_resolve_in_git():
    keys = [it["key"] for it in ITEMS]
    assert len(keys) == len(set(keys))
    titles = {m["title"] for m in TAX["milestones"]}
    for it in ITEMS:
        assert L.lint(L.item_labels(it), TAX) == [], it["key"]
        assert it.get("milestone") in titles | {None}, it["key"]
        if it["cls"] == "limitation":
            assert it.get("reopening"), f"{it['key']}: a limitation needs its reopening condition or accepted limit"
        b = it["backlog"]
        assert re.fullmatch(r"[0-9a-f]{40}", b["commit"])
        try:
            text = subprocess.run(["git", "show", f"{b['commit']}:BACKLOG.md"], cwd=ROOT, capture_output=True,
                                  text=True, check=True).stdout
        except subprocess.CalledProcessError:
            pytest.skip("shallow clone: the linked commits are not all present")
        assert b["heading"] in text.splitlines()[b["line"] - 1], it["key"]
    # today's list (architect 2026-09-29) is all present
    for k in ("dh-game2", "mlb-laptop-only", "soccer-lm-kalshi", "mlb-lm-cadence", "injury-latency", "magicdns",
              "ncaa-spread-ref", "unresolved-positions"):
        assert k in keys


class FakeGH:
    repo = "o/r"

    def __init__(self, labels=(), issues=(), milestones=()):
        self.labels, self.issues, self.ms, self.calls = list(labels), list(issues), list(milestones), []

    def paged(self, path):
        if path.endswith("/labels"):
            return [{"name": n, "color": "x", "description": ""} for n in self.labels]
        if "/milestones" in path:
            return self.ms
        return self.issues

    def rest(self, method, path, body=None):
        self.calls.append((method, path, body))
        if method == "POST" and path.endswith("/issues"):
            n = 100 + len(self.issues)
            x = {"number": n, "node_id": f"I{n}", "body": body["body"], "labels": body["labels"]}
            self.issues.append(x)
            return x
        if method == "POST" and path.endswith("/milestones"):
            self.ms.append({"title": body["title"], "number": len(self.ms) + 1})
            return {"number": len(self.ms)}
        if method == "GET" and "/issues/" in path:
            n = int(path.rsplit("/", 1)[1])
            return {"number": n, "node_id": f"I{n}", "state": "open"}
        return {}

    def graphql(self, q, v=None):
        self.calls.append(("GQL", q[:40], v))
        if "repository(owner" in q and "issue(" in q:
            return {"repository": {"issue": self.closed}}
        return {"repository": {"id": "R1"}}


class FakeProject:
    def __init__(self):
        self.items, self.order, self.status, self.vals = {}, [], {}, {}
        self.fields = {n: {} for n in ("Status", "Track", "Class", "Sport", "Reopening condition", "Due date")}

    def ensure(self, repo_id, tax):
        return True

    def find(self, cid):
        it = self.items.get(cid)
        return (it, self.status.get(it)) if it else (None, None)

    def add(self, cid):
        self.items[cid] = f"item-{cid}"
        return self.items[cid]

    def set(self, item, field, value):
        (self.status if field == "Status" else self.vals.setdefault(item, {})).__setitem__(
            item if field == "Status" else field, value)

    def after(self, item, prev):
        self.order.insert(self.order.index(prev) + 1 if prev else 0, item)


def test_bootstrap_is_idempotent_and_keeps_queue_order():
    gh, proj = FakeGH(labels=["bug"]), FakeProject()
    log = []
    r = L.bootstrap(gh, proj, TAX, ITEMS, log=log.append)
    assert r["created"] == len(ITEMS) and r["board"]["added"] == len(ITEMS)
    made = {c[2]["name"] for c in gh.calls if c[0] == "POST" and c[1].endswith("/labels")}
    assert made == set(L.labels_of(TAX))                                     # exactly the fixed set
    assert any("outside the fixed set" in x and "bug" in x for x in log)     # reported, never deleted
    assert not any(c[0] == "DELETE" for c in gh.calls)
    assert len({c[2]["title"] for c in gh.calls if c[1].endswith("/milestones")}) == 7
    assert proj.order == [f"item-I{100 + i}" for i in range(len(ITEMS))]      # the manifest's order
    lim = next(i for i, it in enumerate(ITEMS) if it["cls"] == "limitation")
    assert proj.status[f"item-I{100 + lim}"] == "Waiting on condition"
    assert proj.status["item-I100"] == "Queue" and proj.vals["item-I100"]["Track"] == ITEMS[0]["track"]
    dh = next(i for i, it in enumerate(ITEMS) if it["key"] == "dh-game2")
    assert "statsapi" in proj.vals[f"item-I{100 + dh}"]["Reopening condition"]
    body = gh.issues[dh]["body"]
    assert "<!-- ledger:dh-game2 -->" in body and "## Reopening condition" in body
    assert re.search(r"\]\(https://github\.com/o/r/blob/[0-9a-f]{40}/BACKLOG\.md#L\d+\)", body)
    # re-run: nothing new, no status reset
    proj.status["item-I100"] = "In progress"
    r2 = L.bootstrap(gh, proj, TAX, ITEMS, log=log.append)
    assert r2["created"] == 0 and r2["board"]["added"] == 0 and proj.status["item-I100"] == "In progress"
    # without the project token the repo side still completes
    assert L.bootstrap(FakeGH(), None, TAX, ITEMS, log=log.append)["board"]["project"] is None


def _iss(n, labels, body=""):
    return {"number": n, "node_id": f"I{n}", "labels": [{"name": x} for x in labels], "body": body}


def test_events_lint_route_and_close_rules():
    gh, proj = FakeGH(), FakeProject()
    got = L.handle(gh, proj, TAX, "issues", {"action": "opened", "issue": _iss(5, ["class:limitation", "bug"],
                                                                               "x\n## Reopening condition\nwhen Y\n")})
    assert "lint-comment" in got and proj.status["item-I5"] == "Waiting on condition"
    assert proj.vals["item-I5"]["Reopening condition"] == "when Y"
    comment = next(c for c in gh.calls if c[1].endswith("/5/comments"))[2]["body"]
    assert "not a block" in comment and "outside the fixed set: bug" in comment
    # a PR: title prefix -> label; Closes #6 -> In progress
    L.handle(gh, proj, TAX, "issues", {"action": "opened", "issue": _iss(6, ["track:K", "class:lane", "sport:all",
                                                                           "size:M"])})
    assert proj.status["item-I6"] == "Queue"
    got = L.handle(gh, proj, TAX, "pull_request", {"action": "opened", "pull_request": {
        "number": 9, "title": "[K3] floors", "body": "Closes #6", "labels": []}})
    assert got == ["labels:track:K", "#6:In progress"] and proj.status["item-I6"] == "In progress"
    # merged PR closes the limitation without "Resolves limitation": reopened, back to Waiting
    gh.closed = {"timelineItems": {"nodes": [{"closer": {"__typename": "PullRequest", "body": "Closes #5"}}]},
                 "comments": {"nodes": []}}
    got = L.handle(gh, proj, TAX, "issues", {"action": "closed", "issue": _iss(5, ["class:limitation"])})
    assert "reopened" in got and proj.status["item-I5"] == "Waiting on condition"
    assert ("PATCH", "repos/o/r/issues/5", {"state": "open"}) in gh.calls
    # a lane closed by its PR -> Done
    got = L.handle(gh, proj, TAX, "issues", {"action": "closed", "issue": _iss(6, ["class:lane"])})
    assert got == ["status:Done"] and proj.status["item-I6"] == "Done"
    # closed by hand without an architect quote -> reopened (rule 2)
    gh.closed = {"timelineItems": {"nodes": [{"closer": None}]}, "comments": {"nodes": [{"body": "done"}]}}
    assert "reopened" in L.handle(gh, proj, TAX, "issues", {"action": "closed", "issue": _iss(6, ["class:lane"])})


def test_workflow_wires_the_script():
    wf = (ROOT / ".github" / "workflows" / "ledger.yml").read_text()
    assert "scripts/ledger.py" in wf and "LEDGER_PROJECT_TOKEN" in wf and "workflow_dispatch" in wf
    for ev in ("issues:", "pull_request:"):
        assert ev in wf


class MergeGH:
    """Issues with labels/state; records writes."""
    repo = "o/r"

    def __init__(self, issues):
        self.issues, self.calls = issues, []

    def rest(self, method, path, body=None):
        self.calls.append((method, path, body))
        if method == "GET" and "/issues/" in path:
            n = int(path.rsplit("/", 1)[1])
            x = self.issues[n]
            return {"number": n, "node_id": f"I{n}", "state": x["state"],
                    "labels": [{"name": lab} for lab in x["labels"]]}
        if method == "GET" and "/pulls/" in path:
            return self.pr
        return {}


def test_merged_pr_closes_its_refs_itself_limitation_rule_kept():
    gh = MergeGH({111: {"state": "open", "labels": ["class:lane"]},
                  90: {"state": "open", "labels": ["class:finding"]},
                  96: {"state": "open", "labels": ["class:limitation"]},
                  109: {"state": "closed", "labels": ["class:finding"]}})
    proj = FakeProject()
    for n in (111, 90, 96):
        proj.add(f"I{n}")
    pr = {"number": 114, "merged": True, "merge_commit_sha": "0128299abc",
          "body": "Closes #111\nCloses #90\nCloses #96\nCloses #109"}
    got = L.handle(gh, proj, TAX, "pull_request", {"action": "closed", "pull_request": pr})
    assert got == ["#90:closed", "#90:Done", "#96:limitation kept open", "#109:already closed",
                   "#111:closed", "#111:Done"], got                          # closes_refs sorts the refs
    assert {c[1] for c in gh.calls if c[0] == "PATCH"} == {"repos/o/r/issues/90", "repos/o/r/issues/111"}
    assert proj.status["item-I111"] == "Done" and "item-I96" not in proj.status
    close = next(c for c in gh.calls if c[1] == "repos/o/r/issues/111" and c[0] == "PATCH")[2]
    assert close == {"state": "closed", "state_reason": "completed"}
    note = next(c[2]["body"] for c in gh.calls if c[1] == "repos/o/r/issues/111/comments")
    assert "Closed by #114 (merged as 0128299)" in note
def test_limitation_needs_the_phrase_and_unmerged_prs_close_nothing():
    gh = MergeGH({96: {"state": "open", "labels": ["class:limitation"]}})
    got = L.handle(gh, None, TAX, "pull_request", {"action": "closed", "pull_request": {
        "number": 5, "merged": True, "body": "Closes #96"}})
    assert got == ["#96:limitation kept open"] and not any(c[0] == "PATCH" for c in gh.calls)
    assert "Resolves limitation" in next(c[2]["body"] for c in gh.calls if c[0] == "POST")
    gh2 = MergeGH({96: {"state": "open", "labels": ["class:limitation"]}})
    got = L.handle(gh2, None, TAX, "pull_request", {"action": "closed", "pull_request": {
        "number": 6, "merged": True, "body": "Closes #96. Resolves limitation."}})
    assert got == ["#96:closed"]
    gh3 = MergeGH({111: {"state": "open", "labels": ["class:lane"]}})
    assert L.handle(gh3, None, TAX, "pull_request", {"action": "closed", "pull_request": {
        "number": 7, "merged": False, "body": "Closes #111"}}) == [] and gh3.calls == []


# ---- ARCHITECT 2026-12-31, addendum 841 item 3(a) (#1405): a card goes back when what moved it ends --

LANE, LIM = ["track:ops", "class:lane", "sport:all", "size:S"], ["track:ops", "class:limitation", "sport:all", "size:S"]


class BoardGH(MergeGH):
    """MergeGH, the open PRs as {number: body}, and GitHub's own answer for a number that names no Issue."""

    def __init__(self, issues, prs=None):
        super().__init__(issues)
        self.prs = prs or {}

    def paged(self, path):
        assert path == "repos/o/r/pulls?state=open", path
        self.calls.append(("PAGED", path, None))
        return [{"number": n, "body": b} for n, b in self.prs.items()]

    def rest(self, method, path, body=None):
        if method == "GET" and "/issues/" in path and int(path.rsplit("/", 1)[1]) not in self.issues:
            raise RuntimeError(f"GET https://api.github.com/{path}: HTTP {getattr(self, 'code', 404)} b'x'")
        return super().rest(method, path, body)


def _board_of(**status):
    """A fake board from I<n>=<Status>."""
    proj = FakeProject()
    for cid, st in status.items():
        proj.status[proj.add(cid)] = st
    return proj


def _open(*numbers, labels=LANE):
    return {n: {"state": "open", "labels": labels} for n in numbers}


def _pr(action, body, number=632, state="closed", **ev):
    return {"action": action, "pull_request": {"number": number, "title": "t", "body": body, "labels": [],
                                               "state": state, "merged": False}, **ev}


def test_841_a_pr_closed_unmerged_returns_its_cards():
    """#632, 2026-10-30: closed without merging, the ledger answered [] and #431 and #620 stayed In progress."""
    gh = BoardGH({**_open(431, 620), **_open(700, labels=LIM)}, prs={9: "Refs #431"})      # a mention declares nothing
    proj = _board_of(I431="In progress", I620="In progress", I700="In progress")
    got = L.handle(gh, proj, TAX, "pull_request", _pr("closed", "Closes #431\nCloses #620, #700"))
    assert got == ["#431:Queue", "#620:Queue", "#700:Waiting on condition"]
    assert proj.status == {"item-I431": "Queue", "item-I620": "Queue", "item-I700": "Waiting on condition"}
    assert not [c for c in gh.calls if c[0] in ("POST", "PATCH")]                # no comment, no Issue is touched
    assert len([c for c in gh.calls if c[0] == "PAGED"]) == 1                    # the open PRs are read once


@pytest.mark.parametrize("status", ["Queue", "Waiting on condition", "Done", None])
def test_841_a_card_that_does_not_read_in_progress_is_left_alone(status):
    gh, proj = BoardGH(_open(431)), _board_of(I431=status)
    assert L.handle(gh, proj, TAX, "pull_request", _pr("closed", "Closes #431")) == []
    assert proj.status == {"item-I431": status} and not [c for c in gh.calls if c[0] == "PAGED"]


def test_841_a_card_another_open_pr_declares_is_kept_and_the_pr_itself_never_counts():
    gh = BoardGH(_open(431, 620), prs={632: "Closes #431\nCloses #620", 640: "Ledger: Closes #431"})
    proj = _board_of(I431="In progress", I620="In progress")
    got = L.handle(gh, proj, TAX, "pull_request", _pr("closed", "Closes #431\nCloses #620"))
    assert got == ["#431:kept In progress (another open PR declares it)", "#620:Queue"]
    assert proj.status == {"item-I431": "In progress", "item-I620": "Queue"}


def test_841_an_issue_no_longer_open_or_off_the_board_or_a_pr_number_moves_nothing():
    gh = BoardGH({5: {"state": "closed", "labels": LANE}, **_open(6)})
    proj = _board_of(I5="In progress")
    assert L.handle(gh, proj, TAX, "pull_request", _pr("closed", "Closes #5\nCloses #6")) == []
    assert proj.status == {"item-I5": "In progress"} and "I6" not in proj.items
    gh.rest = lambda *a: {"number": 7, "node_id": "I5", "state": "open", "labels": [], "pull_request": {}}
    assert L.handle(gh, proj, TAX, "pull_request", _pr("closed", "Closes #7")) == []


def test_841_an_edit_that_takes_the_closing_line_out_returns_the_card():
    gh, proj = BoardGH(_open(431, 620)), _board_of(I431="In progress", I620="In progress")
    got = L.handle(gh, proj, TAX, "pull_request", _pr("edited", "Closes #431\nRefs #620", state="open",
                                                      changes={"body": {"from": "Closes #431\nCloses #620"}}))
    assert got == ["#620:Queue", "#431:In progress"]
    assert proj.status == {"item-I431": "In progress", "item-I620": "Queue"}
    # an edit of the title alone, or of a body that had none before, returns nothing
    proj = _board_of(I431="In progress", I620="In progress")
    for changes in ({"title": {"from": "x"}}, {"body": {"from": None}}, {"body": {}}):
        got = L.handle(gh, proj, TAX, "pull_request", _pr("edited", "Closes #431", state="open", changes=changes))
        assert got == ["#431:In progress"] and proj.status["item-I620"] == "In progress"


def test_841_a_good_ref_swapped_for_a_mistyped_one_still_returns_the_card():
    """The next edit's `from` no longer names #620, so this event is the only one that can return it."""
    gh, proj = BoardGH(_open(620)), _board_of(I620="In progress")
    with pytest.raises(RuntimeError, match="HTTP 404"):                   # the mistyped ref reds the run, as before
        L.handle(gh, proj, TAX, "pull_request", _pr("edited", "Closes #99999", state="open", changes={
            "body": {"from": "Closes #620"}}))
    assert proj.status == {"item-I620": "Queue"}


def test_841_an_edit_to_a_closed_pr_sets_no_card_in_progress():
    """Without it an edit after the close would set In progress again, and nothing would ever return the card."""
    gh, proj = BoardGH(_open(431)), _board_of(I431="Queue")
    assert L.handle(gh, proj, TAX, "pull_request", _pr("edited", "Closes #431", changes={
        "body": {"from": "x"}})) == []
    assert proj.status == {"item-I431": "Queue"}
    # the PR reopened: the card moves again
    assert L.handle(gh, proj, TAX, "pull_request", _pr("reopened", "Closes #431", state="open")) == ["#431:In progress"]


@pytest.mark.parametrize("changes,body,gone", [
    ({"title": {"from": "x"}}, "Closes #431\nCloses #700", False),                 # any edit, the title's too
    ({"body": {"from": "Closes #431\nCloses #700"}}, "Closes #700", True)])        # it takes a line out itself
def test_846_an_edit_of_a_closed_unmerged_pr_returns_what_the_dropped_close_did_not(changes, body, gone):
    """An edit, a close without merging, another edit inside one run's length: the close's run is dropped (#632's
    own fault again). The next edit's run returns the cards, under the same guards."""
    issues = {**_open(431), **_open(700, labels=LIM)}
    gh, proj = BoardGH(issues), _board_of(I431="In progress", I700="In progress")
    got = L.handle(gh, proj, TAX, "pull_request", _pr("edited", body, changes=changes))
    assert got == ["#431:Queue", "#700:Waiting on condition"]
    assert proj.status == {"item-I431": "Queue", "item-I700": "Waiting on condition"}
    # the guards: another open PR declares it; the card reads something else; the Issue is closed
    gh, proj = BoardGH(issues, prs={8: "Closes #431"}), _board_of(I431="In progress", I700="Done")
    got = L.handle(gh, proj, TAX, "pull_request", _pr("edited", body, changes=changes))
    assert got == ["#431:kept In progress (another open PR declares it)"]
    assert proj.status == {"item-I431": "In progress", "item-I700": "Done"}
    # a MERGED PR's edit returns nothing: its Issues were closed by the merge, or are the replay's to close
    ev = _pr("edited", body, changes=changes)
    ev["pull_request"]["merged"] = True
    gh, proj = BoardGH(issues), _board_of(I431="In progress", I700="In progress")
    assert L.handle(gh, proj, TAX, "pull_request", ev) == []
    assert proj.status == {"item-I431": "In progress", "item-I700": "In progress"} and gh.calls == []


@pytest.mark.parametrize("code", [404, 410])
def test_841_a_number_that_names_no_issue_does_not_hold_up_the_others(code):
    gh, proj = BoardGH(_open(620)), _board_of(I620="In progress")
    gh.code = code
    got = L.handle(gh, proj, TAX, "pull_request", _pr("edited", "", state="open", changes={
        "body": {"from": "Closes #99, #620"}}))
    assert got == ["#99:no such Issue", "#620:Queue"]


def test_841_any_other_refusal_still_fails_the_run():
    gh = BoardGH({})
    gh.code = 500
    with pytest.raises(RuntimeError, match="HTTP 500"):
        L.handle(gh, _board_of(), TAX, "pull_request", _pr("closed", "Closes #404"))


def test_841_a_merge_without_the_phrase_returns_the_limitation_to_waiting():
    """docs/LEDGER.md rule 3: "the bot ... returns it to Waiting on condition". The card stayed In progress."""
    body = "Closes #96\nCloses #111"
    pr = {"number": 5, "merged": True, "state": "closed", "body": body}
    gh = BoardGH({**_open(96, labels=LIM), **_open(111)})
    proj = _board_of(I96="In progress", I111="In progress")
    got = L.handle(gh, proj, TAX, "pull_request", {"action": "closed", "pull_request": pr})
    assert got == ["#96:limitation kept open", "#111:closed", "#111:Done", "#96:Waiting on condition"]
    assert proj.status == {"item-I96": "Waiting on condition", "item-I111": "Done"}
    # another open PR declares it: kept; the phrase: closed and Done, as before
    gh, proj = BoardGH(_open(96, labels=LIM), prs={8: "Closes #96"}), _board_of(I96="In progress")
    got = L.handle(gh, proj, TAX, "pull_request", {"action": "closed", "pull_request": {**pr, "body": "Closes #96"}})
    assert got[-1].startswith("#96:kept In progress") and proj.status == {"item-I96": "In progress"}
    got = L.handle(gh, proj, TAX, "pull_request", {"action": "closed", "pull_request": {
        **pr, "body": "Closes #96. Resolves limitation."}})
    assert got == ["#96:closed", "#96:Done"]


def test_846_a_mistyped_number_at_a_merge_stops_nothing_and_then_fails_the_run_by_name():
    """846 item 1(b): "the later closes and the returns all finish. Then the run fails, naming the number." """
    pr = {"number": 5, "merged": True, "state": "closed", "body": "Closes #96\nCloses #100\nCloses #111"}
    for proj in (_board_of(I96="In progress", I111="In progress"), None):          # with the board token and without
        gh = BoardGH({**_open(96, labels=LIM), **_open(111)})
        with pytest.raises(RuntimeError, match=r"PR #5 merged .* names no Issue: #100\. The rest was done: "):
            L.handle(gh, proj, TAX, "pull_request", {"action": "closed", "pull_request": pr})
        assert [c[1] for c in gh.calls if c[0] == "PATCH"] == ["repos/o/r/issues/111"]
        if proj:
            assert proj.status == {"item-I96": "Waiting on condition", "item-I111": "Done"}


@pytest.mark.parametrize("closer,labels,prs,to", [
    ({"__typename": "PullRequest", "body": "Closes #96"}, LIM, {8: "Closes #96"}, "In progress"),
    ({"__typename": "PullRequest", "body": "Closes #96"}, LIM, {8: "Refs #96"}, "Waiting on condition"),
    (None, LANE, {8: "Closes #96"}, "In progress"), (None, LANE, {}, "Queue")])
def test_841_a_close_the_bot_undoes_keeps_a_card_an_open_pr_declares(closer, labels, prs, to):
    gh, proj = BoardGH(_open(96), prs=prs), _board_of(I96="In progress")
    gh.graphql = lambda q, v: {"repository": {"issue": {"timelineItems": {"nodes": [{"closer": closer}]},
                                                       "comments": {"nodes": [{"body": "done"}]}}}}
    got = L.handle(gh, proj, TAX, "issues", {"action": "closed", "issue": _iss(96, labels)})
    assert got == ["reopened", f"status:{to}"] and proj.status == {"item-I96": to}


@pytest.mark.parametrize("labels,prs,to", [(LANE, {}, "Queue"), (LIM, {}, "Waiting on condition"),
                                           (LANE, {8: "Closes #322"}, "In progress"),
                                           (LIM, {8: "Closes #322"}, "In progress"),
                                           (LANE, {8: "Refs #322"}, "Queue")])
def test_841_a_reopened_issues_card_leaves_done(labels, prs, to):
    """#322: Done at #326's merge, reopened on 2026-10-09, and the ledger answered []. 846 item 1(a): no open Issue's
    card rests in Done, one set there by hand included, so a label change or an edit moves it as well."""
    for action in ("reopened", "labeled", "edited"):    # a waiting run is dropped for a newer one: any event will do
        gh, proj = BoardGH(_open(322), prs=prs), _board_of(I322="Done")
        got = L.handle(gh, proj, TAX, "issues", {"action": action, "issue": _iss(322, labels)})
        assert got == [f"status:{to}"] and proj.status == {"item-I322": to}


def test_841_a_closed_issues_card_stays_done_and_only_done_is_left():
    """Read live: a labeled event sent while the Issue was open can run after its close."""
    for action in ("reopened", "labeled", "unlabeled", "edited"):
        gh, proj = BoardGH({322: {"state": "closed", "labels": LANE}}), _board_of(I322="Done")
        assert L.handle(gh, proj, TAX, "issues", {"action": action, "issue": _iss(322, LANE)}) == []
        assert proj.status == {"item-I322": "Done"}
    proj = _board_of(I322="In progress")
    assert L.handle(BoardGH(_open(322)), proj, TAX, "issues", {"action": "reopened", "issue": _iss(322, LANE)}) == []
    assert proj.status == {"item-I322": "In progress"}


def test_841_without_the_board_token_nothing_is_read():
    gh = BoardGH(_open(431))
    assert L.handle(gh, None, TAX, "pull_request", _pr("closed", "Closes #431")) == [] and gh.calls == []
    assert L.handle(gh, None, TAX, "pull_request", _pr("edited", "", state="open", changes={
        "body": {"from": "Closes #431"}})) == [] and gh.calls == []


def test_841_the_workflow_sends_every_event_the_rules_need():
    wf = (ROOT / ".github" / "workflows" / "ledger.yml").read_text()
    issues, prs = (re.search(rf"  {k}:\n    types: \[([^\]]+)\]", wf).group(1).split(", ")
                   for k in ("issues", "pull_request"))
    assert "reopened" in issues and {"opened", "edited", "reopened", "closed"} <= set(prs)


def test_close_merged_replay_refuses_an_unmerged_pr(monkeypatch, capsys):
    gh = MergeGH({})
    gh.pr = {"number": 8, "merged": False, "body": "Closes #1"}
    monkeypatch.setenv("GITHUB_REPOSITORY", "o/r")
    monkeypatch.setenv("GITHUB_TOKEN", "t")
    monkeypatch.delenv("LEDGER_PROJECT_TOKEN", raising=False)
    monkeypatch.setattr(L, "GH", lambda token, repo: gh)
    assert L.main(["close-merged", "8"]) == 1 and "not merged" in capsys.readouterr().out
    wf = (ROOT / ".github" / "workflows" / "ledger.yml").read_text()
    assert "closed]" in wf and '"$LEDGER_MODE" "$LEDGER_PR"' in wf and "${{ inputs.pr }}\n" not in wf.split("run:")[-1]
