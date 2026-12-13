"""按 ERP 公开协议启动站点并操作收银台。业务目录始终在本轮回放下。"""

from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from .office import encode, moment

CLOCK = "2026-12-12T10:00:00+08:00"


class RequestFailed(Exception):
    def __init__(self, code, path, reason):
        self.code = code
        self.path = path
        self.reason = reason
        super().__init__(f"{path} 返回 HTTP {code}，{reason}")


class Client:
    def __init__(self, url: str, log: Path, timeout=60.0):
        self.url = url.rstrip("/")
        self.log = log
        self.timeout = timeout
        self.client = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        self.case = "启动"

    def request(self, method, route, *, data=None, params=None, trace=True, timeout=None):
        query = urllib.parse.urlencode(params or {}, doseq=True)
        path = "/api/" + route.strip("/") + ("?" + query if query else "")
        request = urllib.request.Request(
            self.url + path, method=method,
            data=encode(data).encode("utf-8") if data is not None else None,
            headers={"Content-Type": "application/json; charset=utf-8"},
        )
        start = time.monotonic()
        try:
            response = self.client.open(request, timeout=self.timeout if timeout is None else timeout)
        except urllib.error.HTTPError as ex:
            response = ex
        with response:
            raw = response.read()
            try:
                result = json.loads(raw.decode("utf-8-sig"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                result = {"error": raw.decode("utf-8", errors="replace")}
            if trace:
                with self.log.open("a", encoding="utf-8") as fp:
                    fp.write(encode({
                        "time": moment(), "case": self.case, "method": method, "path": path,
                        "request": data, "status": response.status, "response": result,
                        "milliseconds": round((time.monotonic() - start) * 1000, 2),
                    }) + "\n")
            if response.status >= 400 or "data" not in result:
                raise RequestFailed(response.status, path, result.get("error", "缺少业务结果"))
            return result["data"]

    def get(self, route, **query):
        return self.request("GET", route, params=query)

    def post(self, route, **data):
        return self.request("POST", route, data=data)


def local_port():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def runtime_env(office, *, development=False):
    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    env["CHENGYU_TOOLS"] = str(office.development_tools if development else office.toolchain)
    return env


class Station:
    def __init__(self, office, folder: Path, *, project=None, url="", profile="sample",
                 port=0, clock=CLOCK, timeout=60, startup=None, local_only=False, development=False):
        self.folder = folder
        self.data = folder / "business-data"
        self.profile = profile
        self.local_only = local_only
        self.clock = clock
        self.port = port or (None if url else local_port())
        self.url = url or f"http://127.0.0.1:{self.port}"
        self.project = project.resolve() if project else None
        self.managed = not url
        self.process = None
        self.api = Client(self.url, folder / "requests.jsonl", timeout)
        self.startup = startup or (3600 if profile == "full" else 300)
        self.env = runtime_env(office, development=development)
        self.startups = []

    def begin(self):
        self.api.case = "站点启动"
        if self.managed:
            if not self.project or not (self.project / "run.py").is_file():
                raise ValueError(f"无法找到站点入口 run.py，工程目录为 {self.project}")
            args = [sys.executable, "-B", "run.py", "--data-dir", str(self.data),
                    "--profile", self.profile, "--port", str(self.port), "--clock", self.clock]
            if self.local_only:
                args.append("--local-only")
            started = time.monotonic()
            target = self.folder / "station-output.log"
            with target.open("ab") as out:
                self.process = subprocess.Popen(
                    args, cwd=self.project, env=self.env,
                    stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
            deadline = time.monotonic() + self.startup
            while True:
                if self.process.poll() is not None:
                    tail = target.read_text(encoding="utf-8", errors="replace")[-1200:]
                    raise RuntimeError(f"站点启动中断。详见 {target}\n{tail}")
                try:
                    # 站点先监听，再装载账册。首个状态请求与启动共用等待时间。
                    left = deadline - time.monotonic()
                    if left <= 0:
                        raise TimeoutError(f"尚未等到工作台响应，站点输出见 {target}")
                    status = self.api.request("GET", "status", trace=False, timeout=left)
                    self.startups.append({"directory": self.data.name, "clock": self.clock,
                                          "seconds": round(time.monotonic() - started, 2)})
                    return status
                except (OSError, RequestFailed) as exc:
                    if time.monotonic() >= deadline:
                        raise TimeoutError(f"尚未等到工作台响应，站点输出见 {target}") from exc
                    time.sleep(0.18)
        return self.api.get("status")

    def shutdown(self):
        if self.process and self.process.poll() is None:
            with (self.folder / "station-output.log").open("ab") as out:
                subprocess.run(
                    [sys.executable, "-B", "run.py", "--data-dir", str(self.data), "--stop"],
                    cwd=self.project, env=self.env, stdout=out, stderr=subprocess.STDOUT,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), check=True,
                )
            self.process.wait(timeout=90)
        self.process = None

    def restart(self, clock=None):
        if not self.managed:
            raise ValueError("复开班次需要裁判独立启动的站点")
        self.shutdown()
        if clock is not None:
            self.clock = clock
        return self.begin()
