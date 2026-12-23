# -*- coding: utf-8 -*-
"""MCP Server（Streamable HTTP）：把平台工具集暴露为标准 MCP 服务。

- POST /api/v1/mcp   JSON-RPC 2.0：initialize / notifications/initialized / tools/list / tools/call
- 响应采用 SSE 形态（`event: message` + `data: {...}`），与 Streamable HTTP MCP 客户端兼容。

这样「AI探索性测试助手（测试大脑）」可以直接以 MCP Client 身份接入本平台工具集：
  tools/list 拿清单、tools/call 执行工具，返回统一信封（含 task_id 留痕）。
"""
from __future__ import annotations

import json

from fastapi import APIRouter, Depends, Request
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.services import task_service
from app.services.tools import (  # noqa: F401  导入即注册全部工具（模块级注册，进程内只跑一次）
    knowledge_tools,
    marketing_chain_tools,
    marketing_read_tools,
    marketing_tools,
    marketing_write_tools,
    pfpt_flow_tools,
    pfpt_return_tools,
    pfpt_sales_tools,
    pfpt_tools,
)
from app.services.tools import registry
from app.services.tools.contract import ToolContext

router = APIRouter(tags=["mcp MCP Server"])

PROTOCOL_VERSION = "2025-06-18"
SERVER_INFO = {"name": "auto-test-platform", "version": "0.1.0"}


def _sse(payload: dict) -> Response:
    body = "event: message\n\ndata: " + json.dumps(payload, ensure_ascii=False) + "\n\n"
    return Response(content=body, media_type="text/event-stream")


def _tools_payload() -> list[dict]:
    return [{"name": m["name"], "title": m["title"], "description": m["description"],
             "inputSchema": m["input_schema"]} for m in registry.list_manifests()]


def _persist_and_envelope(name: str, arguments: dict, result, db: Session) -> dict:
    envelope = result.to_dict()
    try:
        record = task_service.record_result(
            db, task_type="tool", rel_id=0, env_id=None, success=result.ok,
            run_log=result.run_log(),
            report={"tool": name, "arguments": arguments, "envelope": envelope, "via": "mcp"},
        )
        envelope["task_id"] = record.id
    except Exception as exc:  # noqa: BLE001  留痕失败不影响工具结果
        envelope["persist_error"] = f"{type(exc).__name__}: {exc}"
    return envelope


def _handle(body: dict, db: Session) -> Response:
    method = body.get("method")
    rid = body.get("id")

    if method == "initialize":
        return _sse({"jsonrpc": "2.0", "id": rid, "result": {
            "protocolVersion": PROTOCOL_VERSION,
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": SERVER_INFO}})

    if method and str(method).startswith("notifications/"):
        return Response(status_code=202)          # 通知：无响应

    if method == "tools/list":
        return _sse({"jsonrpc": "2.0", "id": rid, "result": {"tools": _tools_payload()}})

    if method == "tools/call":
        params = body.get("params") or {}
        name = params.get("name")
        arguments = params.get("arguments") or {}
        result = registry.invoke(name, arguments, ToolContext())
        envelope = _persist_and_envelope(name, arguments, result, db)
        return _sse({"jsonrpc": "2.0", "id": rid, "result": {
            "content": [{"type": "text", "text": json.dumps(envelope, ensure_ascii=False)}],
            "structuredContent": envelope,
            "isError": not result.ok}})

    return _sse({"jsonrpc": "2.0", "id": rid,
                 "error": {"code": -32601, "message": f"Method not found: {method}"}})


@router.post("/mcp", summary="MCP Server (Streamable HTTP)")
async def mcp_endpoint(request: Request, db: Session = Depends(get_db)):
    try:
        body = await request.json()
    except Exception:  # noqa: BLE001
        return _sse({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}})
    if not isinstance(body, dict):
        return _sse({"jsonrpc": "2.0", "id": None,
                     "error": {"code": -32600, "message": "Batch request not supported"}})
    return _handle(body, db)
