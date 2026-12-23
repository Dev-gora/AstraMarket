"""Entry point for ``python -m app``.

``--version`` or ``--check`` prints the version and data folder and exits.
With no flag it starts the local paper-trading app.
"""

from __future__ import annotations

import sys

from app import __version__
from app.config import default_data_dir


def info() -> str:
    return (
        f"AstraMarket {__version__}\n"
        f"Data folder: {default_data_dir()}\n"
        "Paper trading only. No real orders."
    )


def main() -> None:
    if any(arg in ("--version", "-V", "--check") for arg in sys.argv[1:]):
        print(info())
        return
    from app.main import main as run_server

    run_server()


if __name__ == "__main__":
    main()
