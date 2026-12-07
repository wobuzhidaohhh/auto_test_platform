"""统一接口返回格式：{"code": 200, "msg": "success", "data": xxx}（见 demo.md §6）。"""
from typing import Any


def ok(data: Any = None, msg: str = "success") -> dict:
    """成功返回。"""
    return {"code": 200, "msg": msg, "data": data}


def fail(msg: str = "error", code: int = 500, data: Any = None) -> dict:
    """失败返回。"""
    return {"code": code, "msg": msg, "data": data}
