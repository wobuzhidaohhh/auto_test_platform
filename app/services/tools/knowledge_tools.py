# -*- coding: utf-8 -*-
"""知识工具（G7）：把「产品经理」远程 MCP 包成平台工具 pm.ask_product_manager。

凭据 / URL 全部从 settings 注入（「不放进工具入参」）：
    PM_MCP_URL / PM_MCP_TOOL / PM_MCP_TOKEN / PM_MCP_TIMEOUT

用途：测试 AI 作为 MCP Client 主动向产品经理取「业务流程 / 业务规则 / 状态流转」，
再据其设计并组合营销工具跑探索性测试。
"""
from __future__ import annotations

from app.core.config import settings
from app.services.pm_mcp_client import call_tool_once
from app.services.tools.contract import Tool, ToolContext, ToolResult
from app.services.tools.registry import register


def _h_ask_pm(a: dict, c: ToolContext) -> ToolResult:
    url = (settings.PM_MCP_URL or "").strip()
    if not url:
        raise RuntimeError("未配置 PM_MCP_URL（请在 .env 填写产品经理 MCP 地址）")

    meta = c.meta or {}
    arguments: dict = {"message": a["message"]}
    # 会话隔离：入参优先，其次用平台注入的 run 级上下文（一次探索 = 一个 PM 会话）
    arguments["conversation_scope"] = (a.get("conversation_scope")
                                       or meta.get("conversation_scope") or "conversation")
    cid = a.get("conversation_id") or meta.get("conversation_id")
    if cid:
        arguments["conversation_id"] = cid
    uid = a.get("user_id") or meta.get("user_id")
    if uid:
        arguments["user_id"] = uid
    if a.get("product_lines"):
        arguments["inputs"] = {"productLines": a["product_lines"]}

    result = call_tool_once(url, settings.PM_MCP_TOOL or "call_fims-prd", arguments,
                            token=settings.PM_MCP_TOKEN or None,
                            timeout=int(settings.PM_MCP_TIMEOUT or 600))

    answer = "".join(item.get("text") or ""
                     for item in (result.get("content") or [])
                     if item.get("type") == "text")
    structured = result.get("structuredContent") or {}
    data = {
        "answer": answer or structured.get("answer"),
        "conversation_id": structured.get("conversation_id"),
        "run_id": structured.get("run_id"),
        "run_url": structured.get("run_url"),
        "status": structured.get("status"),
        "truncated": structured.get("truncated"),
    }
    return ToolResult(
        ok=not result.get("isError", False),
        data=data,
        key={"conversation_id": data.get("conversation_id"), "run_url": data.get("run_url")},
        raw={"isError": result.get("isError")},
    )


register(Tool(
    name="pm.ask_product_manager", namespace="pm", kind="query", read_only=True,
    title="咨询产品经理(取业务知识)",
    description="向产品经理 AI 提问，获取业务流程/业务规则/状态流转/接口清单，用于设计测试方案。"
                "单次调用通常需数分钟；同一业务线可复用对话（传 conversation_id 或 user_id）。",
    handler=_h_ask_pm,
    input_schema={"type": "object", "properties": {
        "message": {"type": "string", "description": "要问产品经理的用户请求（必填）"},
        "conversation_scope": {"type": "string", "enum": ["conversation", "user"], "default": "conversation"},
        "conversation_id": {"type": "string", "description": "传同一值可继续该会话"},
        "user_id": {"type": "string", "description": "scope=user 时按用户聚合上下文"},
        "product_lines": {"type": "string", "description": "产品线(业务入参 productLines)"}},
        "required": ["message"]},
    output_schema={"type": "object", "properties": {
        "data": {"type": "object", "properties": {
            "answer": {"type": "string"}, "conversation_id": {"type": "string"},
            "run_id": {"type": "string"}, "run_url": {"type": "string"},
            "status": {"type": "string"}, "truncated": {"type": "boolean"}}},
        "key": {"type": "object"}}},
))
