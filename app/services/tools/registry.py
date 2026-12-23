# -*- coding: utf-8 -*-
"""工具注册表：注册 / 清单 / 调用（轻量入参校验 + 计时 + 统一信封收敛）。

- register(tool)         注册一个工具
- list_manifests()       返回全部工具定义（供 GET /tools 与 MCP tools/list）
- invoke(name, args, ctx) 调用一个工具，**任何异常都收敛为失败信封**，不向上抛
"""
from __future__ import annotations

import time
import uuid

from app.services.tools.contract import Tool, ToolContext, ToolResult

_TOOLS: dict[str, Tool] = {}


def register(tool: Tool) -> Tool:
    if tool.name in _TOOLS:
        raise ValueError(f"工具重复注册: {tool.name}")
    _TOOLS[tool.name] = tool
    return tool


def get(name: str) -> Tool | None:
    return _TOOLS.get(name)


def list_tools() -> list[Tool]:
    return list(_TOOLS.values())


def list_manifests() -> list[dict]:
    return [t.manifest() for t in _TOOLS.values()]


def _type_ok(spec_type: str | None, val) -> bool:
    if not spec_type or val is None:
        return True
    if spec_type == "string":
        return isinstance(val, str)
    if spec_type == "integer":
        return isinstance(val, int) and not isinstance(val, bool)
    if spec_type == "number":
        return isinstance(val, (int, float)) and not isinstance(val, bool)
    if spec_type == "boolean":
        return isinstance(val, bool)
    if spec_type == "array":
        return isinstance(val, list)
    if spec_type == "object":
        return isinstance(val, dict)
    return True


def _validate(tool: Tool, args: dict) -> str | None:
    """轻量校验：必填项存在 + 顶层类型基本匹配。返回错误信息或 None。"""
    schema = tool.input_schema or {}
    for key in (schema.get("required") or []):
        if key not in args or args[key] in (None, ""):
            return f"缺少必填参数: {key}"
    for key, val in args.items():
        spec = (schema.get("properties") or {}).get(key) or {}
        if not _type_ok(spec.get("type"), val):
            return f"参数类型不符: {key} 期望 {spec.get('type')}"
    return None


def invoke(name: str, arguments: dict | None = None, ctx: ToolContext | None = None) -> ToolResult:
    call_id = uuid.uuid4().hex[:12]
    tool = get(name)
    if tool is None:
        return ToolResult(ok=False, tool=name, error=f"工具不存在: {name}", call_id=call_id)

    args = arguments or {}
    err = _validate(tool, args)
    if err:
        return ToolResult(ok=False, tool=name, error=err, call_id=call_id)

    started = time.perf_counter()
    try:
        result = tool.handler(args, ctx or ToolContext())
        if not isinstance(result, ToolResult):
            result = ToolResult(ok=True, tool=name, data=result)
    except Exception as exc:  # noqa: BLE001  工具异常统一收敛为失败信封
        result = ToolResult(ok=False, tool=name, error=f"{type(exc).__name__}: {exc}")

    result.tool = result.tool or name
    result.call_id = result.call_id or call_id
    result.elapsed_ms = result.elapsed_ms or int((time.perf_counter() - started) * 1000)
    return result
