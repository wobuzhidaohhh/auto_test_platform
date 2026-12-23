# -*- coding: utf-8 -*-
"""营销工具（复合链路）：一次调用跑完整条链路，出参附带 steps[] 逐步轨迹。

AI 依赖 steps[] 看「每步做了什么、结果如何」，据此决定下一步探索方向。
"""
from __future__ import annotations

from app.services.tools.contract import Tool, ToolContext, ToolResult
from app.services.tools.marketing_tools import _flow
from app.services.tools.registry import register

_NS = "marketing"
_PLAN = {"type": "array", "items": {"type": "object"}}
_OUT = {"type": "object", "properties": {
    "ok": {"type": "boolean"}, "data": {"type": "object"},
    "steps": {"type": "array", "items": {"type": "object"}}}}


def _trace(prefix: str, data) -> list[dict]:
    if not isinstance(data, dict):
        return [{"tool": prefix, "ok": True}]
    steps: list[dict] = []
    for k, v in data.items():
        err = v.get("error") if isinstance(v, dict) else None
        steps.append({"tool": f"{prefix}.{k}", "ok": err is None,
                      "key": {"error": err} if err else {}})
    return steps


def _chain(name: str, data) -> ToolResult:
    steps = _trace(name, data)
    ok = all(s["ok"] for s in steps) if steps else True
    return ToolResult(ok=ok, data=data, steps=steps)


def _h_project_flow(a: dict, c: ToolContext) -> ToolResult:
    return _chain("marketing.run_project_flow", _flow().run_project_flow(
        project_name=a["project_name"], promotion_target=a.get("promotion_target", "product_brand"),
        approve=a.get("approve", True)))


def _h_intention_flow(a: dict, c: ToolContext) -> ToolResult:
    return _chain("marketing.run_intention_flow", _flow().run_intention_flow(
        plan_list=a.get("plan_list"), cooperation_cost=a.get("cooperation_cost", 10),
        promotion_channel_id=a.get("promotion_channel_id", 1), approve=a.get("approve", True)))


def _h_send_flow(a: dict, c: ToolContext) -> ToolResult:
    return _chain("marketing.run_send_flow", _flow().run_send_flow(
        cooperation_id=a["cooperation_id"], auto_flag=a.get("auto_flag", False),
        send_num=a.get("send_num", 1)))


def _h_full_regression(a: dict, c: ToolContext) -> ToolResult:
    return _chain("marketing.run_full_regression", _flow().run_full_regression(
        project_name=a["project_name"], promotion_target=a.get("promotion_target", "product_brand"),
        settlement_type=a.get("settlement_type", "account_deduct"),
        estimated_amount=a.get("estimated_amount", 10), with_send=a.get("with_send", True),
        auto_flag=a.get("auto_flag", False), promotion_channel_id=a.get("promotion_channel_id", 1)))


def _h_stock_out_flow(a: dict, c: ToolContext) -> ToolResult:
    return _chain("marketing.run_stock_out_flow", _flow().run_stock_out_flow(size=a.get("size", 50)))


def _h_order_acceptance(a: dict, c: ToolContext) -> ToolResult:
    return _chain("marketing.run_order_acceptance", _flow().run_order_acceptance(
        cooperation_id=a.get("cooperation_id"), cooperation_url=a.get("cooperation_url")))


def _h_settle_after_establish(a: dict, c: ToolContext) -> ToolResult:
    return _chain("marketing.settle_after_establish", _flow().settle_recharge(
        cooperation_id=a["cooperation_id"], cooperation_code=a.get("cooperation_code"),
        wait_expenses=a.get("wait_expenses", True)))


register(Tool(
    name="marketing.run_project_flow", namespace=_NS, kind="chain", read_only=False,
    title="计划全链(草稿→触审→提交→审批→预算池)",
    description="一次跑完 1→9 计划全链，返回各步结果与预算池。",
    side_effects=["新增并提交计划", "审批通过后生成预算占用"], preconditions=["渠道数据可用"],
    handler=_h_project_flow,
    input_schema={"type": "object", "properties": {
        "project_name": {"type": "string"}, "promotion_target": {"type": "string", "default": "product_brand"},
        "approve": {"type": "boolean", "default": True}}, "required": ["project_name"]},
    output_schema=_OUT,
))
register(Tool(
    name="marketing.run_intention_flow", namespace=_NS, kind="chain", read_only=False,
    title="意向全链(触审→提交→审批)",
    description="一次跑完意向全链，返回 cooperationId 与各步结果。",
    side_effects=["新增意向单", "触发并完成审批"], preconditions=["存在可用项目/子计划"],
    handler=_h_intention_flow,
    input_schema={"type": "object", "properties": {
        "cooperation_cost": {"type": "number", "default": 10},
        "promotion_channel_id": {"type": "integer", "default": 1},
        "approve": {"type": "boolean", "default": True}, "plan_list": _PLAN}}, output_schema=_OUT,
))
register(Tool(
    name="marketing.run_send_flow", namespace=_NS, kind="chain", read_only=False,
    title="寄样全链(库存基线→触审→提交→刷新→库存对比)",
    description="一次跑完寄样全链，返回库存前后对比与寄样单列表。",
    side_effects=["新增寄样单", "库存占用/领用单联动"], preconditions=["合作单已生效"],
    handler=_h_send_flow,
    input_schema={"type": "object", "properties": {
        "cooperation_id": {"type": "integer"}, "auto_flag": {"type": "boolean", "default": False},
        "send_num": {"type": "integer", "default": 1}}, "required": ["cooperation_id"]},
    output_schema=_OUT,
))
register(Tool(
    name="marketing.run_full_regression", namespace=_NS, kind="chain", read_only=False,
    title="营销全量回归(计划→意向→确立→结算→寄样)",
    description="一次跑完整条营销链路，返回每步关键字段（含库存前后对比）。project_name 建议带时间戳避免重复。",
    side_effects=["真实创建项目/意向/合作/结算/寄样等单据"],
    preconditions=["测试环境各域 token 可用"],
    handler=_h_full_regression,
    input_schema={"type": "object", "properties": {
        "project_name": {"type": "string"},
        "promotion_target": {"type": "string", "enum": ["single_spu", "channel_brand", "channel_shop", "product_brand"], "default": "product_brand"},
        "settlement_type": {"type": "string", "enum": ["account_deduct", "flexible", "invoice"], "default": "account_deduct"},
        "estimated_amount": {"type": "number", "default": 10},
        "with_send": {"type": "boolean", "default": True},
        "auto_flag": {"type": "boolean", "default": False},
        "promotion_channel_id": {"type": "integer", "default": 1}}, "required": ["project_name"]},
    output_schema=_OUT,
))
register(Tool(
    name="marketing.run_stock_out_flow", namespace=_NS, kind="chain", read_only=False,
    title="出库全链(取待集单→快递→一键出库→状态/库存)",
    description="自动挑一张待集单出库单跑出库全链，返回出库前后状态与库存。",
    side_effects=["出库", "finance_stock 减少"], preconditions=["存在待集单出库单"],
    handler=_h_stock_out_flow,
    input_schema={"type": "object", "properties": {"size": {"type": "integer", "default": 50}}},
    output_schema=_OUT,
))
register(Tool(
    name="marketing.run_order_acceptance", namespace=_NS, kind="chain", read_only=False,
    title="灵活用工接单5连",
    description="待接单列表→选择接单→确认接单信息→确认接单→接单详情。",
    side_effects=["达人接单"], preconditions=["存在待接单合作"],
    handler=_h_order_acceptance,
    input_schema={"type": "object", "properties": {
        "cooperation_id": {"type": "integer"}, "cooperation_url": {"type": "string"}}},
    output_schema=_OUT,
))
register(Tool(
    name="marketing.settle_after_establish", namespace=_NS, kind="chain", read_only=False,
    title="确立后结算(等费用单→充值账扣结算)",
    description="确立合作通过后，等 FIMS 费用单生成再发起充值账扣结算。",
    side_effects=["费用结算"], preconditions=["确立审批已通过"],
    handler=_h_settle_after_establish,
    input_schema={"type": "object", "properties": {
        "cooperation_id": {"type": "integer"}, "cooperation_code": {"type": "string"},
        "wait_expenses": {"type": "boolean", "default": True}}, "required": ["cooperation_id"]},
    output_schema=_OUT,
))
