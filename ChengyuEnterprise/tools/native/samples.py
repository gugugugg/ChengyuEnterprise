"""岗位训练用工作簿。组合示例直接取上一步的回单，供值班员练习转录。"""

from __future__ import annotations

import copy
import importlib
import inspect
import json
from pathlib import Path
from typing import Callable


BASE = Path(__file__).with_name("examples")
FORM = {
    "post-shift": "morning",
    "purchase-round": "weekly-order",
    "wave": "pick-wave",
    "dock-costs": "dock",
    "cashier-day": "daybook",
}
DESKS = ("store", "supply", "office", "club", "branch", "shift", "region", "reports", "department", "labels")


def take(row: dict, *fields: str) -> dict:
    return {key: row[key] for key in fields if key in row}


class Workbook:
    """同一份演示工作簿中，同一张样单只受理一次。"""

    def __init__(self, jobs: dict[str, Callable]):
        self.jobs = jobs
        self._sheets = {}
        self._stubs = {}

    @staticmethod
    def text(name: str) -> str:
        return (BASE / name).read_text(encoding="utf-8-sig")

    def file(self, stem: str) -> dict:
        return json.loads(self.text(stem + ".json"))

    def form(self, job: str) -> dict:
        stem = FORM.get(job, job)
        if (BASE / (stem + ".json")).is_file():
            return self.file(stem)
        handler = job.replace("-", "_")
        for desk in DESKS:
            module = importlib.import_module(".sample_" + desk, __package__)
            make = getattr(module, handler, None)
            if make:
                return make(self)
        raise KeyError(f"未登记 {job} 的样表")

    def data(self, job: str) -> dict:
        if job not in self._sheets:
            self._sheets[job] = self.form(job)
        return copy.deepcopy(self._sheets[job])

    def part(self, job: str, source: str, **changes) -> dict:
        """由联合单提取窗口单。联合单可能由多个岗位共用。"""
        incoming = self.data(source)
        incoming.update(changes)
        fields = inspect.signature(self.jobs[job]).parameters
        return take(incoming, *fields)

    def run(self, job: str):
        if job not in self._stubs:
            self._stubs[job] = self.jobs[job](**self.data(job))
        return copy.deepcopy(self._stubs[job])
