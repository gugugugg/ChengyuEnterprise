"""Compile the column and heading dictionaries used by printer installation."""

from __future__ import annotations

from pathlib import Path
import subprocess
import tempfile

if __package__:
    from .archive import command
else:
    from archive import command


HOME = Path(__file__).resolve().parent
TABLES = {
    "columns": ("compile_columns", "layout.tsv", "DPColumns.h"),
    "headings": ("compile_headings", "headings.tsv", "DPHeadings.h"),
}


def publish(name: str, profiles: Path, output: Path):
    program, profile, product = TABLES[name]
    output = output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="dp-print-", dir=output) as temp:
        utility = Path(temp) / f"{program}.exe"
        subprocess.run([
            command("g++"), "-std=c++98", "-Iinclude", "-I" + str(output),
            "-static", "-fexec-charset=UTF-8", "clients/" + program + ".cpp", "-o", str(utility),
        ], check=True, cwd=HOME)
        raw = (profiles / profile).read_bytes()
        listing = subprocess.run(
            [str(utility)], input=raw, stdout=subprocess.PIPE, check=True, cwd=HOME,
        )
        content = listing.stdout.replace(b"\r\n", b"\n")
    target = output / product
    if not target.exists() or target.read_bytes() != content:
        target.write_bytes(content)
    return target
