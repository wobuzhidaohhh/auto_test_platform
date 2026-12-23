# -*- coding: utf-8 -*-
"""营销业务工具（Step 1：只读）。把 qa-scripts 里的 `marketing.flow` 只读函数注册为 AI 工具。

依赖：settings.MARKETING_AUTOTEST_PATH 指向 .../Marketing_Full_Regression_Test/auto_test
（即含 `marketing/` 包的目录）。采用**惰性 import**：未配置该路径时平台仍可正常启动，
只有真正调用工具时才会返回「未配置」的可读错误。
"""
from __future__ import annotations

import sys

from app.core.config import settings
from app.services.tools.contract import Tool, ToolContext, ToolResult
from app.services.tools.registry import register

_NS = "marketing"


def _flow():
    """惰性导入营销流程包（把 auto_test 目录加入 sys.path）。"""
    path = (settings.MARKETING_AUTOTEST_PATH or "").strip()
    if not path:
        raise RuntimeError(
            "未配置 MARKETING_AUTOTEST_PATH（请在 .env 填 Marketing_Full_Regression_Test/auto_test 目录）"
        )
    if path not in sys.path:
        sys.path.insert(0, path)
    from marketing import flow  # noqa: PLC0415
    return flow


def _envelope(*, data=None, key=None, message=None, http=200, code=200, raw=None) -> ToolResult:
    return ToolResult(ok=True, data=data, key=key, http=http, code=code, message=message, raw=raw)


# --------------------------------------------------------------------------- #
# 1) marketing.list_channels —— 推广渠道枚举（只读）
# --------------------------------------------------------------------------- #
def _list_channels(args: dict, ctx: ToolContext) -> ToolResult:
    flow = _flow()
    channels = flow.list_channels()
    data = {"channels": [{"id": cid, "name": name} for cid, name in (channels or {}).items()]}
    return _envelope(data=data, key={"count": len(data["channels"])})


register(Tool(
    name="marketing.list_channels", namespace=_NS, kind="query", read_only=True,
    title="查询推广渠道枚举",
    description="返回营销推广渠道（id 与名称），用于后续计划/意向的 promotionChannelId。",
    handler=_list_channels,
    input_schema={"type": "object", "properties": {}},
    output_schema={"type": "object", "properties": {
        "data": {"type": "object", "properties": {
            "channels": {"type": "array", "items": {"type": "object", "properties": {
                "id": {"type": "integer"}, "name": {"type": "string"}}}}}}}},
))


# --------------------------------------------------------------------------- #
# 2) marketing.list_projects —— 项目/计划列表（只读）
# --------------------------------------------------------------------------- #
def _list_projects(args: dict, ctx: ToolContext) -> ToolResult:
    flow = _flow()
    data = flow.project_list(
        tab=args.get("tab", "all"),
        page_num=args.get("page_num", 1),
        page_size=args.get("page_size", 20),
    ) or {}
    return _envelope(data=data, key={"count": len(data.get("list") or [])})


register(Tool(
    name="marketing.list_projects", namespace=_NS, kind="query", read_only=True,
    title="查询推广计划列表",
    description="按 tab 分页查询项目/计划列表（状态查询用）；返回 list。",
    handler=_list_projects,
    input_schema={"type": "object", "properties": {
        "tab": {"type": "string", "default": "all"},
        "page_num": {"type": "integer", "default": 1},
        "page_size": {"type": "integer", "default": 20},
    }},
    output_schema={"type": "object", "properties": {
        "data": {"type": "object", "properties": {
            "list": {"type": "array", "items": {"type": "object"}}}}}},
))


# --------------------------------------------------------------------------- #
# 3) marketing.get_project_detail —— 项目详情（只读）
# --------------------------------------------------------------------------- #
def _get_project_detail(args: dict, ctx: ToolContext) -> ToolResult:
    flow = _flow()
    data = flow.project_detail(project_id=args["project_id"], user_id=args.get("user_id")) or {}
    return _envelope(data=data, key={
        "projectId": data.get("id"),
        "projectName": data.get("projectName"),
        "projectStatus": data.get("projectStatus"),
    })


register(Tool(
    name="marketing.get_project_detail", namespace=_NS, kind="query", read_only=True,
    title="查询推广计划详情",
    description="按 projectId 查项目详情：计划/子计划、预算、状态。只读，不改数据。",
    handler=_get_project_detail,
    input_schema={"type": "object", "properties": {
        "project_id": {"type": "integer", "description": "项目ID"},
        "user_id": {"type": "integer", "description": "查询用户ID，默认操作人"},
    }, "required": ["project_id"]},
    output_schema={"type": "object", "properties": {
        "data": {"type": "object", "properties": {
            "id": {"type": "integer"},
            "projectName": {"type": "string"},
            "projectStatus": {"type": "string"},
            "projectStatusDesc": {"type": "string"},
            "totalBudget": {"type": "number"},
            "planSheets": {"type": "array", "items": {"type": "object"}},
        }},
        "key": {"type": "object"},
    }},
))
