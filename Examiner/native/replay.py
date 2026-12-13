"""Replay Chengyu native operator workflows against the selected final project."""

from __future__ import annotations

import argparse
from collections import Counter
from contextlib import contextmanager
import importlib.util
import json
import os
from pathlib import Path
import sys
import tempfile

from exercise import CATALOGUE, Trial


ROOT = Path(__file__).resolve().parent
DEFAULT_PROJECT = ROOT.parent.parent / "ChengyuEnterprise"


def args_for_replay():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", type=Path, default=DEFAULT_PROJECT)
    parser.add_argument("--jsonl", type=Path)
    parser.add_argument("--generation", type=int)
    parser.add_argument("--id", nargs="+", dest="ids")
    parser.add_argument("--publish", action="store_true", help="record a verified author baseline")
    return parser.parse_args()


def load_cases():
    for script in sorted((ROOT / "business").glob("g*.py")):
        spec = importlib.util.spec_from_file_location(script.stem, script)
        scope = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(scope)


@contextmanager
def project_context(project: Path):
    saved = Path.cwd()
    sys.path.insert(0, str(project))
    os.chdir(project)
    try:
        yield
    finally:
        os.chdir(saved)
        sys.path.remove(str(project))


def replay(case: Trial):
    row = {
        "id": case.key,
        "scenario": case.title,
        "expected": case.expected,
        "actual": None,
    }
    try:
        value = case.invoke()
        row["status"] = "pass" if value == case.expected else "fail"
        row["actual"] = value
    except Exception as error:
        row["status"] = "error"
        row["detail"] = f"{type(error).__name__}: {error}"
    return row


def encode(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def publish(rows):
    path = ROOT / "issues.jsonl"
    prior = {}
    if path.exists():
        prior = {entry["id"]: entry for entry in map(json.loads, path.read_text("utf-8").splitlines())}
    for row in rows:
        case = CATALOGUE[row["id"]]
        if row["status"] == "error":
            raise SystemExit(f"不可登记运行错误 {case.key}: {row['detail']}")
        data = case.issue(row)
        if case.key in prior:
            old = prior[case.key]
            if data["status"] == "retired":
                data["actual"] = old["actual"]
            for key in ("tags", "notes", "related", "origin"):
                if key in old and key not in data:
                    data[key] = old[key]
        prior[case.key] = data
    path.write_text("".join(encode(prior[key]) + "\n" for key in sorted(prior)), encoding="utf-8")


def main() -> int:
    args = args_for_replay()
    project = args.project.resolve(strict=True)
    target = args.jsonl.resolve() if args.jsonl else None
    if args.publish and project != DEFAULT_PROJECT.resolve():
        raise SystemExit("台账发布仅使用出题目录。")
    if not (os.getenv("TMP") and Path(os.environ["TMP"]).drive.upper() == project.drive.upper()):
        scratch = ROOT / "runtime"
        scratch.mkdir(exist_ok=True)
        tempfile.tempdir = str(scratch)
    with project_context(project):
        load_cases()
        rows = []
        for key, case in sorted(CATALOGUE.items()):
            if args.generation and args.generation != case.generation:
                continue
            if args.ids and key not in args.ids:
                continue
            rows.append(replay(case))
    if args.publish:
        publish(rows)
    if target:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("".join(encode(row) + "\n" for row in rows), encoding="utf-8")
    else:
        for row in rows:
            print(encode(row))
    print(dict(Counter(row["status"] for row in rows)), file=sys.stderr)
    return int(any(row["status"] != "pass" for row in rows))


if __name__ == "__main__":
    raise SystemExit(main())
