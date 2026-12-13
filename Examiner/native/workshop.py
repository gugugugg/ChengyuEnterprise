"""Run the old stand-alone counter clients using an isolated build destination."""

from __future__ import annotations

from contextlib import contextmanager
import csv
from io import StringIO
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory


HERE = Path(__file__).resolve().parent


@contextmanager
def build_directory():
    runtime = HERE / "runtime"
    runtime.mkdir(exist_ok=True)
    with TemporaryDirectory(prefix="department-", dir=runtime) as folder:
        yield CounterKit(Path(folder))


class CounterKit:
    def __init__(self, folder: Path):
        self.project = Path.cwd()
        self.kit = self.project / "integrations" / "legacy" / "depstore"
        self.directory = folder
        self.env = dict(os.environ)
        self.env.update({"TMP": str(folder), "TEMP": str(folder), "PYTHONUTF8": "1"})

    def run(self, args, cwd=None, data=b"", env=None, check=True):
        changes = dict(self.env)
        changes.update(env or {})
        result = subprocess.run(
            [str(arg) for arg in args], cwd=cwd or self.project,
            input=data, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=changes,
        )
        if check and result.returncode:
            detail = result.stderr.decode("utf-8", "replace")[:480]
            raise RuntimeError(f"{args[0]} exited {result.returncode}. {detail}")
        return result

    def script(self, filename: str, *args, **options):
        return self.run([sys.executable, "-B", self.kit / filename, *args], **options)

    def build(self, out: str, *targets, **options):
        destination = self.directory / out
        return self.script("kit.py", *targets, "--out", destination, **options)

    def use(self, where: str, name: str, content: str = "", *args):
        path = self.directory / where
        result = self.run([path / (name + ".exe"), *args], cwd=path, data=content.encode("utf-8"))
        return list(csv.DictReader(StringIO(result.stdout.decode("utf-8")), delimiter="\t"))

    def manifest(self, path: str, env: dict):
        result = self.build(path, "dplist", env=env, check=False)
        if result.returncode:
            return False
        folder = self.directory / path
        from integrations.legacy.depstore import turnover
        body = turnover([{"code": "西点", "sales": 3600, "tickets": 1}], "2026-12-11", "CN01")
        (folder / "CN01.dps").write_bytes(body["text"].encode(body["encoding"]))
        rows = self.use(path, "dplist")
        return len(rows) == 1 and rows[0]["status"] == "ok" and rows[0]["office"] == "CN01"

    def toolchain(self, profile: str):
        candidates = []
        if profile == "recent":
            if os.environ.get("CY_GCC_NEXT"):
                candidates.append(Path(os.environ["CY_GCC_NEXT"]))
            home = os.environ.get("CHENGYU_TOOLS")
            if home:
                candidates.append(Path(home) / "gcc-next")
            candidates.append(Path("F:/Development/msys64/mingw64"))
        else:
            if os.environ.get("CY_GCC_HOME"):
                candidates.append(Path(os.environ["CY_GCC_HOME"]))
            candidates.append(Path("D:/mingw/mingw64"))
            resolved = shutil.which("g++")
            if resolved:
                candidates.append(Path(resolved).parent)
        for home in candidates:
            binary = home if home.name.lower() == "bin" else home / "bin"
            if (binary / "g++.exe").is_file():
                return {
                    "CY_GCC_HOME": str(binary), "CXXFLAGS": "",
                    "PATH": str(binary) + os.pathsep + self.env["PATH"],
                }
        standard = "gnu++20" if profile == "recent" else "gnu++17"
        return {"CXXFLAGS": "-std=" + standard}

    def dependencies(self):
        home = self.env.get("CY_GCC_HOME", "")
        if home:
            root = Path(home)
            binary = root if root.name.lower() == "bin" else root / "bin"
            tool = binary / "gcc.exe"
        else:
            tool = "gcc"
        result = self.run([
            tool, "-MM", "-std=c89", "-Iinclude", "clients/dpscan.c"
        ], cwd=self.kit)
        joined = result.stdout.decode("utf-8").replace("\\\r\n", " ").replace("\\\n", " ")
        return [item for item in joined.partition(":")[2].split() if item.lower().endswith(".h")]
