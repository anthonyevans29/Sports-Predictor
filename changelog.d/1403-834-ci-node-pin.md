## 2026-12-30 (#1403: CI pins node by a step of its own)
- **.github/workflows/ci.yml:** each of the two jobs that run the suite sets up node 24 by its own step, just before pytest (ARCHITECT 2026-12-30 13:21 ET, addendum 834 item 3(25)). 24 is the major the runner's image already carries, so what the tests run under does not change today.
- **tests/test_ci_node_pin.py:** fails if either job runs pytest with no such step before it, with no stated version, or with a step that may be skipped.
- **scripts/README.md:** three references to lines of ci.yml, moved by the new steps.
- No source, export, model or Desk change. Refs #1266.
