# -*- coding: utf-8 -*-
"""批发批退（pfpt）工具公共层：惰性导入 + 统一信封 + 请求/响应 trace 采集。

trace 采集是关键：`ApiClient.trace` 记录了每次调用的
「真实请求体(入参) + HTTP 状态 + 业务 code/message + 响应(出参)」，
工具把它带回统一信封（raw.trace），供测试报告在失败时标注入参/出参。
"""
from __future__ import annotations

import json
import sys

from app.core.config import settings
from app.services.tools.contract import Tool, ToolContext, ToolResult
from app.services.tools.registry import register

_NS = "pfpt"
_TRACE_LIMIT = 2000      # 单条 trace 的 request/response 截断长度


def _pfpt():
    path = (settings.PFPT_AUTOTEST_PATH or "").strip()
    if not path:
        raise RuntimeError("未配置 PFPT_AUTOTEST_PATH（.env 里填 pifapitui 目录）")
    if path not in sys.path:
        sys.path.insert(0, path)
    from pfpt import api, settings as pfpt_settings  # noqa: PLC0415
    return api, pfpt_settings


def _dump(obj, limit: int = _TRACE_LIMIT) -> str:
    try:
        text = json.dumps(obj, ensure_ascii=False, default=str)
    except (TypeError, ValueError):
        text = str(obj)
    return text if len(text) <= limit else text[:limit] + "...(truncated)"


def _trace(api_inst, n: int = 3) -> list:
    try:
        entries = list(getattr(api_inst.client, "trace", []) or [])[-n:]
    except Exception:  # noqa: BLE001
        return []
    out = []
    for e in entries:
        out.append({
            "key": e.get("key"),
            "path": e.get("path"),
            "url": e.get("url"),
            "request": _dump(e.get("request")),
            "http_status": e.get("http_status"),
            "biz_code": e.get("biz_code"),
            "biz_message": e.get("biz_message"),
            "response": _dump(e.get("response")) if e.get("response") is not None else None,
            "error": e.get("error"),
            "duration_ms": e.get("duration_ms"),
        })
    return out


def run_pfpt(fn) -> ToolResult:
    """执行一个 pfpt 调用：fn(inst, cfg, mod) -> (data, key)。

    - inst：PfptApi 实例；cfg：pfpt.settings 模块；mod：pfpt.api 模块；
    - 成功/失败都带回 trace（入参/出参），失败由 _call 内部捕获（不向上抛）。
    """
    try:
        mod, cfg = _pfpt()
    except Exception as exc:  # noqa: BLE001
        return ToolResult(ok=False, error=f"{type(exc).__name__}: {exc}")
    inst = mod.PfptApi()
    try:
        data, key = fn(inst, cfg, mod)
        return ToolResult(ok=True, data=data, key=key or {}, raw={"trace": _trace(inst)})
    except Exception as exc:  # noqa: BLE001  ApiError / 其它异常统一收敛
        return ToolResult(ok=False, error=str(exc), raw={"trace": _trace(inst)})
    finally:
        try:
            inst.client.close()
        except Exception:  # noqa: BLE001
            pass


def reg(name: str, title: str, handler, *, props=None, required=None, read_only: bool = True,
        kind: str = "query", description: str | None = None,
        side_effects=None, preconditions=None) -> None:
    """注册一个 pfpt 工具（统一 namespace，统一 output 结构）。"""
    schema: dict = {"type": "object", "properties": props or {}}
    if required:
        schema["required"] = required
    register(Tool(
        name=name, namespace=_NS, title=title, description=description or title,
        handler=handler, kind=kind, read_only=read_only,
        side_effects=side_effects or [], preconditions=preconditions or [],
        input_schema=schema, output_schema={"type": "object"},
    ))
