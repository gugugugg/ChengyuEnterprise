"""岗位文件与工作表之间的格式选择。设备文件保留实际字节顺序和行尾。"""

from __future__ import annotations

import base64
from dataclasses import dataclass
from pathlib import Path
from typing import Callable


@dataclass(frozen=True)
class Document:
    extension: str
    input_job: str
    field: str
    encoding: str = ""
    paths: tuple[str, ...] = ()
    inspect: Callable | None = None

    @property
    def binary(self):
        return self.field in ("data", "stream")

    def source(self, path: Path, encoding: str = ""):
        if self.field == "path":
            return {"path": str(path)}
        raw = path.read_bytes()
        if self.binary:
            body = base64.b64encode(raw).decode("ascii")
        else:
            codec = encoding or (self.inspect(raw) if self.inspect else self.encoding)
            body = raw.decode(codec)
        result = {self.field: body}
        if self.extension in (".lx", ".hdt"):
            result["encoding"] = encoding or self.encoding
        if self.extension == ".fxr":
            result["source"] = path.stem
        return result

    def record(self, value):
        if isinstance(value, str):
            return {self.field: value}
        if isinstance(value, list) and len(value) == 1:
            return self.record(value[0])
        if not isinstance(value, dict):
            raise ValueError("请以 --pick 选择需要导出的单份交换文件")
        if self.field in value and isinstance(value[self.field], str):
            return value
        for name in self.paths:
            if name in value:
                return self.record(value[name])
        raise ValueError(f"请用 --pick 选择含 {self.field} 的一份 {self.extension} 单据")

    def to_bytes(self, value, encoding):
        item = self.record(value)
        data = item[self.field]
        if self.binary:
            return base64.b64decode(data)
        return data.encode(encoding or item.get("encoding") or self.encoding)


def header_codec(data):
    intro = data.partition(b"\n")[0].rstrip(b"\r").split(b"\t")
    if intro[:1] == [b"LPR2"] and len(intro) >= 5:
        return intro[4].decode("ascii")
    if intro[:1] == [b"LYD2"] and len(intro) >= 4:
        return intro[3].decode("ascii")
    raise ValueError("设备文件缺少字库说明")


FORMATS = {
    profile.extension: profile
    for profile in (
        Document(".dps", "counter-import", "text", "gb18030", ("statement",)),
        Document(".dpb", "folder-read", "data"),
        Document(".bfi", "pay-review", "text", "gb18030", ("batches",)),
        Document(".hdt", "station-import", "stream", "gbk"),
        Document(".lx", "tape-read", "text", "gbk"),
        Document(".lpr", "label-read", "text", "gb18030", ("files",), header_codec),
        Document(".lyd", "label-upload", "text", "gb18030", (), header_codec),
        Document(".fxr", "rate-import", "text", "gb18030"),
        Document(".xml", "campaign-book", "path"),
        Document(".html", "", "html", "utf-8", ("book",)),
        Document(".svg", "", "svg", "utf-8", ("pages",)),
    )
}


def device_input(job: str, path: Path, encoding=""):
    kind = FORMATS.get(path.suffix.lower())
    if kind is None or job != kind.input_job:
        return None
    return kind.source(path, encoding)


def device_output(path: Path | None, explicit_format: str):
    if path is None or explicit_format:
        return None
    form = FORMATS.get(path.suffix.lower())
    if form and form.field != "path":
        return form
    return None


def save_device(path: Path, form: Document, value, encoding=""):
    data = form.to_bytes(value, encoding)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
