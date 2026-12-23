# -*- coding: utf-8 -*-
"""工具契约：统一的工具声明与返回信封（AI 可发现、可调用、可组合）。

设计要点：
- 每个工具 = 一条 Tool（name/title/description/read_only/side_effects/input_schema/output_schema/handler）；
- 所有工具都返回同一种 ToolResult，经 to_dict() 产出统一信封，AI 无需逐工具猜格式；
- 凭据 / 域名「不放进工具入参」，由 ToolContext（运行环境）注入，避免被模型乱填或泄漏。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable


@dataclass
class ToolContext:
    """工具运行上下文：注入环境/凭据/关联任务等（不会出现在工具入参里）。"""
    env: dict = field(default_factory=dict)      # 如 {"base_url": "...", "headers": {...}}
    env_id: int | None = None
    task_id: int | None = None
    user: str | None = None
    meta: dict = field(default_factory=dict)     # 额外上下文（如 run 级 conversation_id）


@dataclass
class ToolResult:
    """统一返回信封（AI 决策主要看 ok/data/key，取证看 raw/steps）。"""
    ok: bool
    tool: str = ""
    data: Any = None
    key: dict | None = None          # 链路要传下去的关键字段（如 cooperationId）
    http: int | None = None
    code: Any = None
    message: str | None = None
    error: str | None = None
    raw: Any = None
    steps: list[dict] | None = None  # 复合工具的逐步轨迹
    elapsed_ms: int = 0
    call_id: str | None = None

    def to_dict(self) -> dict:
        envelope = {
            "ok": self.ok,
            "tool": self.tool,
            "http": self.http,
            "code": self.code,
            "message": self.message,
            "error": self.error,
            "data": self.data,
            "key": self.key or {},
            "steps": self.steps or [],
            "elapsed_ms": self.elapsed_ms,
            "call_id": self.call_id,
        }
        if self.raw is not None:
            envelope["raw"] = self.raw
        return envelope

    def run_log(self) -> str:
        flag = "OK" if self.ok else "FAIL"
        detail = ""
        if self.error:
            detail = f" - {self.error}"
        elif self.message:
            detail = f" - {self.message}"
        return f"[{flag}] {self.tool} http={self.http} code={self.code} ({self.elapsed_ms}ms){detail}"


Handler = Callable[[dict, ToolContext], "ToolResult"]


@dataclass
class Tool:
    """工具声明。handler(args, ctx) -> ToolResult。"""
    name: str
    title: str
    description: str
    handler: Handler
    namespace: str = "tool"
    kind: str = "action"             # query 只读 / action 写 / chain 复合链路
    read_only: bool = True
    side_effects: list[str] = field(default_factory=list)
    preconditions: list[str] = field(default_factory=list)
    input_schema: dict = field(default_factory=lambda: {"type": "object", "properties": {}})
    output_schema: dict = field(default_factory=lambda: {"type": "object"})

    def manifest(self) -> dict:
        """给 AI / 前端的工具定义（不含 handler）。"""
        return {
            "name": self.name,
            "title": self.title,
            "description": self.description,
            "namespace": self.namespace,
            "kind": self.kind,
            "read_only": self.read_only,
            "side_effects": self.side_effects,
            "preconditions": self.preconditions,
            "input_schema": self.input_schema,
            "output_schema": self.output_schema,
        }
