# -*- coding: utf-8 -*-
"""验证「产品经理」远程 MCP 服务连通性（Streamable HTTP / JSON-RPC 2.0）。

按官方要求，必须走 MCP 协议（不能当普通 REST/OpenAPI 调）：
    1. POST initialize                  -> 建立连接（响应头返回 Mcp-Session-Id）
    2. POST notifications/initialized   -> 初始化完成通知（无响应）
    3. POST tools/list                  -> 取服务端最新工具定义（不要手写 Schema）
    4. POST tools/call                  -> 调用工具，例如 call_fims-prd

用法：
    python scripts/verify_pm_mcp.py                       # 连接 + 列出工具
    python scripts/verify_pm_mcp.py --call "帮我梳理营销链路的业务规则与状态流转"
    python scripts/verify_pm_mcp.py --tool call_fims-prd --user-id xinqi --scope user
"""
import argparse
import json
import sys

import requests

MCP_URL = "https://malo.vsigo.cn/api/v1/agents/2f97a962-ce45-45e7-a01b-43dd68b4a45f/mcp"
DEFAULT_TOOL = "call_fims-prd"
# 服务端会用自己支持的协议版本回包；这里按由新到旧尝试
PROTOCOL_CANDIDATES = ("2025-06-18", "2025-03-26", "2024-11-05", "2024-10-07")
ACCEPT = "application/json, text/event-stream"


def _headers(session_id: str | None) -> dict:
    h = {"Content-Type": "application/json", "Accept": ACCEPT}
    if session_id:
        h["Mcp-Session-Id"] = session_id
    return h


def _parse_response(resp) -> dict | None:
    """Streamable HTTP 的响应可能是 application/json，也可能是 text/event-stream(SSE)。

    两个坑（已在真实服务上踩过）：
    1. 响应体不带 charset，requests 会按 ISO-8859-1 解码 -> 中文乱码；这里强制 utf-8。
    2. 超长 SSE 单行若用 resp.iter_lines() 会被按 ~512 字节切成碎片（data: 行被截断）；
       改为整体读取 resp.text 再按行解析，避免截断。
    """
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
        self.timeout = timeout
        self.session_id: str | None = None
        self.protocol_version: str | None = None
        self._id = 0
        self.extra_headers: dict = {}
        if token:
            self.extra_headers["Authorization"] = f"Bearer {token}"

    def _next_id(self) -> int:
        self._id += 1
        return self._id

    def _post(self, body: dict) -> dict | None:
        headers = _headers(self.session_id)
        headers.update(self.extra_headers)
        resp = requests.post(
            self.url, headers=headers, json=body, timeout=self.timeout, stream=True
        )
        sid = resp.headers.get("Mcp-Session-Id") or resp.headers.get("mcp-session-id")
        if sid:
            self.session_id = sid
        if resp.status_code >= 400:
            raise RuntimeError(f"HTTP {resp.status_code}: {resp.text[:400]}")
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
                    "protocolVersion": pv,
                    "capabilities": {},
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
                continue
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


def main() -> int:
    parser = argparse.ArgumentParser(description="验证产品经理 MCP 连通性")
    parser.add_argument("--url", default=MCP_URL, help="MCP 服务地址（默认产品经理）")
    parser.add_argument("--tool", default=DEFAULT_TOOL, help="要调用的工具名")
    parser.add_argument("--call", default=None, help="调用工具时的用户请求（message）")
    parser.add_argument("--scope", default="conversation", choices=["user", "conversation"],
                        help="上下文作用域（默认 conversation）")
    parser.add_argument("--user-id", default="", help="用户ID（scope=user 时传稳定值）")
    parser.add_argument("--token", default=None, help="可选：malo 平台 token")
    parser.add_argument("--timeout", type=int, default=120)
    args = parser.parse_args()

    client = McpClient(args.url, token=args.token, timeout=args.timeout)
    print(f"[1/4] initialize -> {args.url}")
    init = client.initialize()
    print(f"      server: {init.get('serverInfo')}")
    print(f"      protocolVersion: {client.protocol_version}")
    print(f"      session: {client.session_id}")

    client.notify("notifications/initialized")
    print("[2/4] notifications/initialized 已发送")

    print("[3/4] tools/list")
    tools = client.list_tools()
    print(f"      共 {len(tools)} 个工具：")
    for t in tools:
        print(f"        - {t.get('name')}: {t.get('description')}")
        schema = t.get("inputSchema") or {}
        required = schema.get("required") or []
        props = list((schema.get("properties") or {}).keys())
        print(f"          required={required}  properties={props}")

    if not args.call:
        print("[4/4] 跳过 tools/call（未传 --call）")
        print("\n[OK] MCP 连接与 tools/list 验证通过")
        return 0

    print(f"[4/4] tools/call -> {args.tool}")
    arguments = {"message": args.call, "conversation_scope": args.scope}
    if args.user_id:
        arguments["user_id"] = args.user_id
    result = client.call_tool(args.tool, arguments)
    print("      返回 isError =", result.get("isError"))
    for item in (result.get("content") or []):
        if item.get("type") == "text":
            print("      ---- text ----")
            print(item.get("text"))
        else:
            print(f"      ---- {item.get('type')} ----")
    print("\n[OK] tools/call 验证通过")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:  # noqa: BLE001
        print(f"[FAIL] {exc}")
        sys.exit(1)
