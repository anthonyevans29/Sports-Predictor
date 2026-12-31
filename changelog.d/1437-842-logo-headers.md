## 2026-12-31 (#1437: the logo in the Cockpit's header and the admin page's header)
- **tools/cockpit.html, src/web/templates/admin.html:** the operator's logo stands before the name, drawn inline, so neither page asks for a file (ARCHITECT addendum 842 item 6(b)). No page of the Desk's exports changes.
- **tests/test_logo_842.py:** what each page draws is held to `docs/assets/logo.svg` shape by shape, and the file to its sha256 (addendum 848 item 5(a)).
