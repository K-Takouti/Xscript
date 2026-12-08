"""Run with python -m xscript.application.gui; keep spawned worker imports side-effect free."""

from . import main


if __name__ == "__main__":
    raise SystemExit(main())
