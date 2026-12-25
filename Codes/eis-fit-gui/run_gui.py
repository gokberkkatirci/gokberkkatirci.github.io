#!/usr/bin/env python
"""Entry point for the EIS GUI application."""

from importlib.util import find_spec
import sys


REQUIRED_MODULES = (
    "numpy",
    "scipy",
    "matplotlib",
    "PyQt5",
)


def find_missing_modules():
    """Return required import names that are unavailable."""
    return [name for name in REQUIRED_MODULES if find_spec(name) is None]


def main():
    """Validate the environment and launch the desktop application."""
    missing = find_missing_modules()

    if missing:
        print(
            "Missing required Python packages: " + ", ".join(missing),
            file=sys.stderr,
        )
        print(
            "Install the bounded dependencies in a virtual environment with:\n"
            "  python3 -m pip install -r requirements.txt",
            file=sys.stderr,
        )
        return 1

    from eis_gui.main import run

    run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
