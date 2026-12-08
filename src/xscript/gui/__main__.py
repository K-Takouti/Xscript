"""Compatibility launcher; prefer python -m xscript.application.gui."""

from xscript.application.gui import main

if __name__ == "__main__":
    raise SystemExit(main())
