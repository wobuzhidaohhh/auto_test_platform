# -*- coding: utf-8 -*-
"""产品经理远程 MCP 客户端（Streamable HTTP / JSON-RPC 2.0）。

踩过并已处理的两个坑：
1. 响应体不带 charset，requests 默认按 ISO-8859-1 解码 -> 中文乱码；这里强制 utf-8；
2. 超长 SSE 单行用 resp.iter_lines() 会被按 ~512 字节切成碎片（data: 行被截断）；
   改为整体读取 resp.text 再按行解析。
"""
from __future__ import annotations

import json

import requests

ACCEPT = "application/json, text/event-stream"
PROTOCOL_CANDIDATES = ("2025-06-18", "2025-03-26", "2024-11-05", "2024-10-07")


def _headers(session_id: str | None, token: str | None) -> dict:
    h = {"Content-Type": "application/json", "Accept": ACCEPT}
    if session_id:
        h["Mcp-Session-Id"] = session_id
    if token:
        h["Authorization"] = f"Bearer {token}"
    return h


def _parse_response(resp) -> dict | None:
    ctype = resp.headers.get("Content-Type", "")
    resp.encoding = "utf-8"
    text = resp.text or ""
    if "text/event-stream" in ctype or "data:" in text:
        for line in text.splitlines():
            line = line.strip()
            if not line.startswith("data:"):
                continue
            payload = line[5:].strip()
            if not payload or payload == "[DONE]":
                continue
            try:
                return json.loads(payload)
            except ValueError:
                continue
        return None
    try:
        return json.loads(text)
    except ValueError:
        return None


class McpClient:
    """最小可用的 Streamable HTTP MCP 客户端（仅用 requests，无需 mcp SDK）。"""

    def __init__(self, url: str, token: str | None = None, timeout: int = 120):
        self.url = url
        self.token = token
        self.timeout = timeout
        self.session_id: str | None = None
        self.protocol_version: str | None = None
        self._id = 0

    def _next_id(self) -> int:
        self._id += 1
        return self._id

    def _post(self, body: dict) -> dict | None:
        resp = requests.post(self.url, headers=_headers(self.session_id, self.token),
                             json=body, timeout=self.timeout, stream=True)
        sid = resp.headers.get("Mcp-Session-Id") or resp.headers.get("mcp-session-id")
        if sid:
            self.session_id = sid
        if resp.status_code >= 400:
            raise RuntimeError(f"Agent HTTP {resp.status_code}: {resp.text[:400]}")
        return _parse_response(resp)

    def request(self, method: str, params: dict | None = None) -> dict | None:
        body = {"jsonrpc": "2.0", "id": self._next_id(), "method": method}
        if params is not None:
            body["params"] = params
        return self._post(body)

    def notify(self, method: str, params: dict | None = None) -> None:
        body = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            body["params"] = params
        self._post(body)

    def initialize(self) -> dict:
        last_err = None
        for pv in PROTOCOL_CANDIDATES:
            try:
                result = self.request("initialize", {
                    "protocolVersion": pv, "capabilities": {},
                    "clientInfo": {"name": "auto-test-platform", "version": "1.0.0"},
                })
            except Exception as exc:  # noqa: BLE001
                last_err = exc
                continue
            if result and result.get("result"):
                self.protocol_version = result["result"].get("protocolVersion", pv)
                return result["result"]
            if result and result.get("error"):
                last_err = result["error"]
        raise RuntimeError(f"initialize 失败: {last_err}")

    def list_tools(self) -> list[dict]:
        result = self.request("tools/list", {})
        if not result or "result" not in result:
            raise RuntimeError(f"tools/list 失败: {result}")
        return result["result"].get("tools", [])

    def call_tool(self, name: str, arguments: dict) -> dict:
        result = self.request("tools/call", {"name": name, "arguments": arguments})
        if not result or "result" not in result:
            raise RuntimeError(f"tools/call 失败: {result}")
        return result["result"]


def call_tool_once(url: str, tool: str, arguments: dict, token: str | None = None,
                   timeout: int = 600) -> dict:
    """一次性调用：initialize + notifications/initialized + tools/call。"""
    client = McpClient(url, token=token, timeout=timeout)
    client.initialize()
    client.notify("notifications/initialized")
    return client.call_tool(tool, arguments)
