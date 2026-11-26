"""Command-line entry point."""

from __future__ import annotations

import argparse
from collections.abc import Sequence

from rrlint import __version__


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="rrlint",
        description="Lint and compare event-contract resolution rules.",
    )
    parser.add_argument("--version", action="version", version=f"rrlint {__version__}")
    parser.add_subparsers(dest="command")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command is None:
        parser.print_help()
    return 0
