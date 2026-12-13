"""出题台账、轮次资料与文件导出。"""

from __future__ import annotations

import csv
import json
import os
import sqlite3
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Iterable


def moment() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def stamp() -> str:
    return datetime.now().strftime("%Y%m%d-%H%M%S-%f")


def encode(obj: object) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def read_lines(path: Path):
    with path.open(encoding="utf-8-sig") as source:
        for number, line in enumerate(source, 1):
            if line.strip():
                try:
                    yield number, json.loads(line)
                except json.JSONDecodeError as exc:
                    raise ValueError(f"{path} 第 {number} 行无法读取 JSON，列 {exc.colno}") from exc


def read_sheet(path: Path):
    with path.open(encoding="utf-8-sig", newline="") as fp:
        yield from csv.DictReader(fp)


def write_sheet(path: Path, keys: Iterable[str], rows: Iterable[dict]):
    path.parent.mkdir(parents=True, exist_ok=True)
    # Excel 在 Windows 下通过 BOM 识别中文，newline 留给 csv 模块处理。
    with path.open("w", encoding="utf-8-sig", newline="") as target:
        writer = csv.DictWriter(target, list(keys), extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def write_json(path: Path, data: object):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def write_text(path: Path, body: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body.rstrip() + "\n", encoding="utf-8")


@dataclass(frozen=True)
class Office:
    home: Path

    @property
    def examiner(self):
        return self.home / "Examiner"

    @property
    def catalog(self):
        return self.examiner / "issues"

    @property
    def results(self):
        return self.home / "Results" / "judge"

    @property
    def distribution(self):
        return self.home / "Distribution" / "ChengyuEnterprise"

    @property
    def toolchain(self):
        """发题和交卷共用分发工具。出题方开发目录不随发题环境传递。"""
        selected = os.environ.get("CHENGYU_TOOLS")
        if selected:
            path = Path(selected).resolve()
            if path != (self.home / "Toolchain").resolve():
                return path
        return self.home / "Distribution" / "Toolchain"

    @property
    def development_tools(self):
        selected = os.environ.get("CHENGYU_TOOLS")
        return Path(selected).resolve() if selected else self.home / "Toolchain"

    def run_dir(self, run_id: str):
        return self.results / "rounds" / run_id

    def connect(self) -> sqlite3.Connection:
        self.catalog.mkdir(parents=True, exist_ok=True)
        database = self.catalog / "registry.sqlite3"
        initial = self.catalog / "initial.sql"
        first = not database.exists()
        db = sqlite3.connect(database)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        db.executescript(Path(__file__).with_name("tables.sql").read_text(encoding="utf-8"))
        if first and initial.is_file():
            db.executescript(initial.read_text(encoding="utf-8"))
        return db


def get_run(db, run_id):
    row = db.execute("SELECT * FROM rounds WHERE id = ?", (run_id,)).fetchone()
    if row is None:
        raise ValueError(f"没有轮次 {run_id}，用 rounds 查看已登记轮次")
    return dict(row)


def edition(db):
    return db.execute("SELECT coalesce(max(number), 0) FROM catalogs").fetchone()[0]


def audit(db, action, run_id, subject, before, after, reviewer=""):
    db.execute(
        """INSERT INTO decisions
           (time, action, round_id, subject, reviewer, before_json, after_json)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (moment(), action, run_id, subject, reviewer,
         encode(before) if before is not None else None,
         encode(after) if after is not None else None),
    )
