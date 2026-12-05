---
name: reinstall-after-pull
description: "After git pull, reinstall backend into .venv: new deps (jinja2, qrcode added 2026-12-05) otherwise fail tests with ModuleNotFoundError"
metadata:
  type: feedback
---

On 2026-12-05 a pull brought `jinja2` and `qrcode` into `backend/pyproject.toml`. Giulio's `.venv` did not have them, so 10 tests (test_handout, test_upload) failed with ModuleNotFoundError, which looked like broken code at first.

**Why:** the venv is installed with `pip install -e ./backend`; editable installs pick up code changes but not new dependencies.
**How to apply:** after any pull that touches `backend/pyproject.toml`, run `<venv python> -m pip install -e "./backend[dev]"` (`.venv/bin/python` on macOS/Linux, `.venv\Scripts\python.exe` on Windows) before running tests or the server. Since 2026-12-05 pypdf is pinned (7.2.0) for the quote check: a `test_bundle_is_current` failure after a pull usually means the venv still has another pypdf, so reinstall first (see [[pdf-reader-pinned]]).
