"""Launch the workbench without side effects when a worker imports this file."""

from xscript.gui import main


if __name__ == "__main__":
    raise SystemExit(main())
