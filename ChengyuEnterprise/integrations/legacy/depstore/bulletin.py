"""Package the fee notice program for the item maintenance console."""

from __future__ import annotations

import argparse
from pathlib import Path
import shutil

if __package__:
    from . import archive, kit, metadata
else:
    import archive
    import kit
    import metadata


def prepare(output: Path, library: Path, copy_guide: bool):
    distributor = kit.Workshop(
        output, library=library,
        extra=("-funsigned-char",),
    )
    status = distributor.perform(["dpchange", "dpcontract"])
    if not status and copy_guide:
        shutil.copyfile(metadata.PROFILES / "contracts.csv", output / "contracts.csv")
    return status


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=archive.DEFAULT_OUT / "merchandise")
    parser.add_argument("--library", type=Path, default=kit.BASELINE)
    parser.add_argument("--terms", action="store_true")
    args = parser.parse_args()
    return prepare(args.out, args.library, args.terms)


if __name__ == "__main__":
    raise SystemExit(main())
