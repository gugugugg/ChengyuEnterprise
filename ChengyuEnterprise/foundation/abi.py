"""Bindings shared by the till, receiving station and the end-of-day job."""

from __future__ import annotations

import atexit
import ctypes as ct
import shutil
import tempfile
import _ctypes
import os
from functools import lru_cache
from pathlib import Path

Amount = ct.c_int64
Quantity = ct.c_int64
Rate = ct.c_int32
Status = ct.c_int32


class RegisterError(ValueError):
    def __init__(self, code: int, message: str) -> None:
        self.code = code
        super().__init__(message)


class Record(ct.Structure):
    def as_dict(self) -> dict:
        return {name: getattr(self, name) for name, *_ in self._fields_}


@lru_cache(maxsize=1)
def library() -> ct.CDLL:
    path = Path(__file__).resolve().parent / "out" / "chengyu.dll"
    name = os.getenv("CY_NATIVE_LIB")
    source = Path(name).resolve() if name else path
    # Windows locks all loaded PE images. Each till keeps the build it opened at start of shift.
    with source.open("rb") as stream:
        with tempfile.NamedTemporaryFile(prefix="Chengyu-", suffix=".dll", delete=False) as image:
            shutil.copyfileobj(stream, image)
    staged = Path(image.name)
    try:
        module = ct.CDLL(str(staged))
    except OSError:
        staged.unlink()
        raise

    def unload() -> None:
        _ctypes.FreeLibrary(module._handle)
        staged.unlink(missing_ok=True)

    atexit.register(unload)
    module.cy_message.argtypes = [Status]
    module.cy_message.restype = ct.c_char_p
    return module


@lru_cache(maxsize=None)
def entry(name: str, result, *parameters):
    func = getattr(library(), name)
    func.restype = result
    func.argtypes = list(parameters)
    return func


def check(code: int) -> None:
    if code:
        detail = library().cy_message(code)
        raise RegisterError(code, detail.decode("utf-8"))
