"""Optional desktop UI. Importing this package does not load Qt or plotting."""


def main() -> int:
    """Launch the standalone PyQt6 application."""
    from multiprocessing import freeze_support
    import sys

    freeze_support()
    try:
        from .app import run
    except ModuleNotFoundError as error:
        if error.name != "PyQt6":
            raise
        print(
            'The desktop UI requires PyQt6. Install with: python -m pip install "xscript[gui,qutip]"',
            file=sys.stderr,
        )
        return 1
    return run()


__all__ = ["main"]
