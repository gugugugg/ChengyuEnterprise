"""Native department evidence and traceable issue identity."""

from __future__ import annotations

from dataclasses import dataclass
import json
from typing import Callable


@dataclass
class Trial:
    key: str
    generation: int
    module: str
    category: str
    title: str
    location: str
    cause: str
    steps: str
    expected: object
    severity: str
    discovery: str
    repair: str
    invoke: Callable
    relates: tuple[str, ...]
    origin: str

    def issue(self, row: dict) -> dict:
        record = {
            "id": self.key,
            "gen": self.generation,
            "module": self.module,
            "category": self.category,
            "title": self.title,
            "where": self.location,
            "cause": self.cause,
            "steps": self.steps,
            "expected": json.dumps(self.expected, ensure_ascii=False),
            "actual": json.dumps(row["actual"], ensure_ascii=False),
            "severity": self.severity,
            "discovery": self.discovery,
            "repair": self.repair,
            "scenario": self.title,
            "status": "active" if row["status"] == "fail" else "retired",
            "origin": self.origin,
            "evidence": f"python Examiner/native/replay.py --id {self.key}",
        }
        if self.relates:
            record["related"] = list(self.relates)
        return record


CATALOGUE: dict[str, Trial] = {}


def operator(
    index: int, gen: int, module: str, category: str, title: str,
    where: str, cause: str, steps: str, expected: object,
    grades: str = "P2 D3 F2",
    *,
    related: tuple[str, ...] = (),
    origin: str = "seeded",
):
    def attach(fn):
        key = f"NATIVE-{index:03d}"
        if key in CATALOGUE:
            raise ValueError(f"重复编号 {key}")
        severity, discovery, repair = grades.split()
        CATALOGUE[key] = Trial(
            key, gen, module, category, title, where, cause, steps, expected,
            severity, discovery, repair, fn, related, origin,
        )
        return fn
    return attach
