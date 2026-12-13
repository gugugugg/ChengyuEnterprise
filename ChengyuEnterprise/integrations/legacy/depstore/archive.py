"""Make a DPStore settlement archive for the standalone department head."""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import shutil
import subprocess

HOME = Path(__file__).resolve().parent
DEFAULT_OUT = HOME.parents[2] / "foundation" / "out" / "depstore"


def command(tool: str):
    home = os.environ.get("CY_GCC_HOME")
    if not home:
        return shutil.which(tool) or tool
    directory = Path(home)
    if directory.name.lower() != "bin":
        directory = directory / "bin"
    return str(directory / (tool + ".exe"))


def archive(output: Path, library: Path | None = None) -> Path:
    output = output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    artifact = (library or output / "libdpbill.a").resolve()
    artifact.parent.mkdir(exist_ok=True, parents=True)
    member = output / "billing.o"
    subprocess.run([
        command("gcc"), "-std=c89", "-O2", "-Wall", "-Iinclude",
        "-c", "src/billing.c", "-o", str(member),
    ], cwd=HOME, check=True)
    subprocess.run([command("ar"), "rcs", str(artifact), str(member)], cwd=HOME, check=True)
    return artifact


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--library", type=Path, help="where to place the archive")
    args = parser.parse_args()
    print(archive(args.out, args.library))


if __name__ == "__main__":
    main()
