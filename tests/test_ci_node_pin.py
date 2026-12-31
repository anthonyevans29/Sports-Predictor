"""CI pins node by a step of its own (ARCHITECT 2026-12-30 13:21 ET, addendum 834 item 3(25)): "DEV 1: one small PR
that pins node in the workflow by a step of its own, before PR 1 merges."

Many Cockpit tests run the page's own functions under node and skip where node is missing. Every CI job that runs the
suite sets node up, at a stated version, before pytest starts, so they do not depend on what the runner's image holds."""
import re
from pathlib import Path

CI = Path(__file__).resolve().parents[1] / ".github" / "workflows" / "ci.yml"


def _jobs(text: str) -> dict:
    """{job name: its text}, comment lines dropped, so a step that is only commented out is no step."""
    body = "\n".join(ln for ln in text.split("\njobs:\n", 1)[1].splitlines() if not ln.lstrip().startswith("#"))
    parts = re.split(r"^  ([\w-]+):$", body, flags=re.M)
    return dict(zip(parts[1::2], parts[2::2]))


def test_every_job_that_runs_the_suite_pins_node_before_it():
    jobs = {name: re.split(r"^      - ", job, flags=re.M)[1:] for name, job in _jobs(CI.read_text("utf-8")).items()}
    suite = {name: steps for name, steps in jobs.items() if any("python -m pytest" in s for s in steps)}
    assert set(suite) == {"smoke", "smoke-py310"}, sorted(jobs)
    for name, steps in suite.items():
        node = [i for i, s in enumerate(steps) if "uses: actions/setup-node@" in s]
        tests = [i for i, s in enumerate(steps) if "python -m pytest" in s]
        assert len(node) == 1 and node[0] < tests[0], (name, node, tests)
        assert re.search(r'node-version: "\d+(\.\d+)*"', steps[node[0]]), (name, steps[node[0]])
        assert not re.search(r"^\s*(if|continue-on-error):", steps[node[0]], re.M), (name, steps[node[0]])
