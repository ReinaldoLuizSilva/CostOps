"""Command-line entry point for CostOps."""

import argparse
from collections.abc import Sequence
from importlib.metadata import version


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="costops")
    parser.add_argument(
        "--version", action="version", version=f"%(prog)s {version('costops')}"
    )
    parser.parse_args(argv)
    return 0
