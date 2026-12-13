"""终端作业结果的列选择、打印预览和分栏导出。"""

from __future__ import annotations

import csv
import inspect
import io
import json
from dataclasses import dataclass
from pathlib import Path


def select(root, name: str):
    source = root
    if not name:
        return source
    for part in name.split("."):
        if isinstance(source, (list, tuple)):
            source = source[int(part)]
        else:
            source = source[part]
    return source


def _leaf(value):
    if value is None:
        return ""
    if isinstance(value, (list, tuple, dict)):
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    if isinstance(value, bool):
        return "是" if value else "否"
    return value


@dataclass(frozen=True)
class Column:
    source: str
    heading: str

    @classmethod
    def parse(cls, value: str):
        path, _, heading = value.partition("=")
        return cls(path, heading or path)

    def value(self, row: dict):
        if "." not in self.source:
            return _leaf(row.get(self.source))
        return _leaf(select(row, self.source))


def columns(records: list[dict], supplied: list[str] | None = None):
    if supplied:
        return [Column.parse(name) for name in supplied]
    ordered = {}
    for row in records:
        for key in row:
            ordered.setdefault(key, key)
    return [Column(key, str(key)) for key in ordered]


def table_rows(value):
    if isinstance(value, dict):
        return [value]
    if isinstance(value, (tuple, list)):
        return [row if isinstance(row, dict) else {"value": row} for row in value]
    return [{"value": value}]


def delimited(value, separator: str = ",", fields: list[str] | None = None):
    records = table_rows(value)
    definitions = columns(records, fields)
    if not definitions:
        return ""
    stream = io.StringIO(newline="")
    writer = csv.writer(stream, delimiter=separator, lineterminator="\r\n")
    writer.writerow([column.heading for column in definitions])
    for row in records:
        writer.writerow([column.value(row) for column in definitions])
    return stream.getvalue()


def _paper(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        if "text" in value:
            yield str(value["text"])
        elif "pages" in value and isinstance(value["pages"], list):
            for page in value["pages"]:
                yield from _paper(page)
        elif "rows" in value and isinstance(value["rows"], list):
            yield from _paper(value["rows"])
        elif "lines" in value and isinstance(value["lines"], list):
            yield from _paper(value["lines"])
        else:
            for key, data in value.items():
                yield f"{key}  {_leaf(data)}"
    elif isinstance(value, (tuple, list)):
        for row in value:
            yield from _paper(row)
    else:
        yield str(value)


def as_text(value):
    content = "\n".join(_paper(value))
    if content and not content.endswith("\n"):
        content += "\n"
    return content


def encode(value, format: str, compact: bool = False, fields: list[str] | None = None) -> str:
    if format == "json":
        indent = None if compact else 2
        return json.dumps(value, ensure_ascii=False, indent=indent) + "\n"
    if format in {"csv", "tsv"}:
        return delimited(value, "," if format == "csv" else "\t", fields)
    if format == "text":
        return as_text(value)
    raise ValueError(f"无法输出 {format} 格式")


def destination(path: Path | None, format: str):
    if format:
        return format
    if path:
        return {
            ".csv": "csv", ".tsv": "tsv", ".tab": "tsv", ".txt": "text", ".prn": "text",
        }.get(path.suffix.lower(), "json")
    return "json"


def write_output(
    path: Path, body: str, format: str, encoding: str | None = None,
):
    codec = encoding or ("utf-8-sig" if format in {"csv", "tsv"} else "utf-8")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding=codec, newline="") as stream:
        stream.write(body)


def field_help(fn) -> list[dict]:
    parameters = inspect.signature(fn).parameters.values()
    result = []
    for field in parameters:
        optional = field.default is not inspect.Parameter.empty
        annotation = field.annotation
        if annotation is inspect.Parameter.empty:
            datatype = ""
        elif isinstance(annotation, str):
            datatype = annotation
        else:
            datatype = inspect.formatannotation(annotation)
        if field.kind == inspect.Parameter.VAR_KEYWORD:
            result.append({"name": "**" + field.name, "type": "附加选项", "required": False})
            continue
        current = {
            "name": field.name, "type": datatype, "required": not optional,
        }
        if optional:
            current["default"] = field.default
        result.append(current)
    return result


def show_job(name: str, fn, caption: str, guide: str = ""):
    print(f"{name}    {caption}")
    print()
    for item in field_help(fn):
        label = item["name"]
        if item["required"]:
            state = "必填"
        else:
            default = item.get("default")
            text = json.dumps(default, ensure_ascii=False)
            state = f"可选，缺省 {text}"
        print(f"  {label:24} {item['type']:28} {state}")
    if fn.__doc__:
        print()
        print(inspect.cleandoc(fn.__doc__))
    print()
    print(f"  python -m tools.native {name} --sample -o input.json")
    print(f"  python -m tools.native {name} input.json -o result.json")
    if guide:
        print(f"  对应手册    {guide}")
