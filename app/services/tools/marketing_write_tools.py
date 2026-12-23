# -*- coding: utf-8 -*-
"""营销工具（写操作）：会真实创建/提交/审批/结算，全部标注 side_effects 与 preconditions。

约定：写工具 `read_only=False`；失败由 registry 统一收敛为 ok=False 信封；
触审类返回自带 http/code 的字典时，用 _probe 保留其真实状态。
"""
from __future__ import annotations

from app.services.tools.contract import Tool, ToolContext, ToolResult
from app.services.tools.marketing_tools import _envelope, _flow
from app.services.tools.registry import register

_NS = "marketing"
_OUT = {"type": "object"}
_FEES = {"type": "array", "items": {"type": "object", "properties": {
    "amount": {"type": "number"}, "feeType": {"type": "string"},
    "settlementType": {"type": "string", "enum": ["flexible", "invoice", "account_deduct"]}}}}
_PLAN = {"type": "array", "items": {"type": "object", "properties": {
    "projectId": {"type": "integer"}, "planId": {"type": "integer"},
    "subPlanId": {"type": "integer"}, "allotRatio": {"type": "number"}}}}


def _probe(data) -> ToolResult:
    """触审/校验类返回自带 http/code 时，按真实状态给出 ok。"""
    if isinstance(data, dict) and "http" in data:
        ok = data.get("http") == 200 and data.get("code") in (None, 200, "200", 0, "0")
        return ToolResult(ok=ok, http=data.get("http"), code=data.get("code"),
                          message=data.get("message"), data=data)
    return _envelope(data=data)


# --------------------------------------------------------------------------- #
# 项目 / 计划
# --------------------------------------------------------------------------- #
def _h_create_project_draft(a: dict, c: ToolContext) -> ToolResult:
    d = _flow().create_project_draft(project_name=a["project_name"],
                                     promotion_target=a.get("promotion_target", "product_brand"),
                                     total_budget=a.get("total_budget", 10))
    return _envelope(data=d, key={"projectId": (d or {}).get("id")})


def _h_check_project_repeat(a: dict, c: ToolContext) -> ToolResult:
    d = _flow().project_check_repeat(project_name=a["project_name"],
                                     promotion_type=a.get("promotion_type", "spu_brand"))
    return _probe(d)


def _h_submit_project(a: dict, c: ToolContext) -> ToolResult:
    flow = _flow()
    detail = flow.project_detail(project_id=a["project_id"])
    d = flow.submit_project(project_name=a["project_name"], detail=detail,
                            project_id=a["project_id"],
                            promotion_target=a.get("promotion_target", "product_brand"))
    return _envelope(data=d, key={"projectId": a["project_id"]})


def _h_approve_project(a: dict, c: ToolContext) -> ToolResult:
    d = _flow().approve_project(project_id=a["project_id"],
                                audit_state=a.get("audit_state", "AUDIT_PASSED"))
    return _envelope(data=d, key={"projectId": a["project_id"]})


def _h_close_project(a: dict, c: ToolContext) -> ToolResult:
    return _envelope(data=_flow().close_project(project_id=a["project_id"]),
                     key={"projectId": a["project_id"]})


register(Tool(
    name="marketing.create_project_draft", namespace=_NS, kind="action", read_only=False,
    title="新建推广计划(存草稿)",
    description="新建推广计划并保存为草稿，返回 projectId；后续据此查询详情后提交。",
    side_effects=["新增一条草稿推广计划"], preconditions=["渠道/品牌基础数据可用"],
    handler=_h_create_project_draft,
    input_schema={"type": "object", "properties": {
        "project_name": {"type": "string", "description": "项目名(建议唯一)"},
        "promotion_target": {"type": "string", "enum": ["single_spu", "channel_brand", "channel_shop", "product_brand"], "default": "product_brand"},
        "total_budget": {"type": "number", "default": 10}}, "required": ["project_name"]},
    output_schema=_OUT,
))
register(Tool(
    name="marketing.check_project_repeat", namespace=_NS, kind="query", read_only=True,
    title="计划提交触审(查重/触审)",
    description="提交前的触审/查重探测，返回 http/code/isAudit 等，不产生写操作。",
    handler=_h_check_project_repeat,
    input_schema={"type": "object", "properties": {
        "project_name": {"type": "string"}, "promotion_type": {"type": "string", "default": "spu_brand"}},
        "required": ["project_name"]}, output_schema=_OUT,
))
register(Tool(
    name="marketing.submit_project", namespace=_NS, kind="action", read_only=False,
    title="提交推广计划审批",
    description="按 projectId 取详情后提交审批（内部自动拉取 planSheets）。",
    side_effects=["计划进入待审批", "触发视客审批流"], preconditions=["项目已保存草稿"],
    handler=_h_submit_project,
    input_schema={"type": "object", "properties": {
        "project_id": {"type": "integer"}, "project_name": {"type": "string"},
        "promotion_target": {"type": "string", "default": "product_brand"}},
        "required": ["project_id", "project_name"]}, output_schema=_OUT,
))
register(Tool(
    name="marketing.approve_project", namespace=_NS, kind="action", read_only=False,
    title="推广计划审批(通过/驳回)",
    description="对计划审批：audit_state=AUDIT_PASSED 通过 / REJECTED 驳回。",
    side_effects=["计划状态变更", "通过后生成预算占用"], preconditions=["计划处于待审批"],
    handler=_h_approve_project,
    input_schema={"type": "object", "properties": {
        "project_id": {"type": "integer"},
        "audit_state": {"type": "string", "enum": ["AUDIT_PASSED", "REJECTED"], "default": "AUDIT_PASSED"}},
        "required": ["project_id"]}, output_schema=_OUT,
))
register(Tool(
    name="marketing.close_project", namespace=_NS, kind="action", read_only=False,
    title="关闭推广计划(反向)",
    description="关闭推广计划；关闭后不再参与预算与任务统计。",
    side_effects=["计划关闭"], preconditions=["计划存在"],
    handler=_h_close_project,
    input_schema={"type": "object", "properties": {"project_id": {"type": "integer"}},
                  "required": ["project_id"]}, output_schema=_OUT,
))


# --------------------------------------------------------------------------- #
# 意向 / 合作
# --------------------------------------------------------------------------- #
def _h_intention_audit(a: dict, c: ToolContext) -> ToolResult:
    d = _flow().intention_audit(cooperation_cost=a.get("cooperation_cost", 10),
                                promotion_channel_id=a.get("promotion_channel_id", 1))
    return _probe(d)


def _h_submit_intention(a: dict, c: ToolContext) -> ToolResult:
    d = _flow().submit_intention(promotion_channel_id=a.get("promotion_channel_id", 1),
                                 promotion_channel_name=a.get("promotion_channel_name", "小红书"),
                                 estimated_amount=a.get("estimated_amount", 10),
                                 plan_list=a.get("plan_list"))
    d = d or {}
    return _envelope(data=d, key={"cooperationId": d.get("id"),
                                  "cooperationCode": d.get("cooperationCode")})


def _h_approve_cooperation(a: dict, c: ToolContext) -> ToolResult:
    d = _flow().approve_cooperation(cooperation_id=a["cooperation_id"],
                                    audit_state=a.get("audit_state", "AUDIT_PASSED"))
    return _envelope(data=d, key={"cooperationId": a["cooperation_id"]})


def _h_check_coop_repeat(a: dict, c: ToolContext) -> ToolResult:
    d = _flow().check_cooperation_repeat(id=a["id"], plan_list=a.get("plan_list"),
                                         fees=a.get("fees"),
                                         promotion_channel_id=a.get("promotion_channel_id", 1),
                                         cooperation_code=a.get("cooperation_code", ""))
    return _probe(d)


def _h_establish_cooperation(a: dict, c: ToolContext) -> ToolResult:
    d = _flow().establish_cooperation(id=a["id"], plan_list=a.get("plan_list"), fees=a.get("fees"),
                                      cooperation_code=a.get("cooperation_code", ""),
                                      promotion_channel_id=a.get("promotion_channel_id", 1),
                                      estimated_amount=a.get("estimated_amount", 10))
    return _envelope(data=d, key={"cooperationId": a["id"]})


register(Tool(
    name="marketing.intention_audit", namespace=_NS, kind="query", read_only=True,
    title="意向单触审",
    description="意向提交前的触审探测，返回 isAudit/auditLevel/auditReason，不写数据。",
    handler=_h_intention_audit,
    input_schema={"type": "object", "properties": {
        "cooperation_cost": {"type": "number", "default": 10},
        "promotion_channel_id": {"type": "integer", "default": 1}}}, output_schema=_OUT,
))
register(Tool(
    name="marketing.submit_intention", namespace=_NS, kind="action", read_only=False,
    title="提交合作意向单",
    description="提交意向单进入待审批，返回 cooperationId/cooperationCode（确立/寄样要用）。",
    side_effects=["新增意向单", "触发审批流"], preconditions=["存在可用项目/子计划"],
    handler=_h_submit_intention,
    input_schema={"type": "object", "properties": {
        "promotion_channel_id": {"type": "integer", "default": 1},
        "promotion_channel_name": {"type": "string", "default": "小红书"},
        "estimated_amount": {"type": "number", "default": 10},
        "plan_list": _PLAN}}, output_schema=_OUT,
))
register(Tool(
    name="marketing.approve_cooperation", namespace=_NS, kind="action", read_only=False,
    title="意向/合作审批(通过/驳回)",
    description="对意向单或合作单审批：AUDIT_PASSED 通过 / REJECTED 驳回。",
    side_effects=["状态变更", "确立审批通过后生成费用单"], preconditions=["处于待审批"],
    handler=_h_approve_cooperation,
    input_schema={"type": "object", "properties": {
        "cooperation_id": {"type": "integer"},
        "audit_state": {"type": "string", "enum": ["AUDIT_PASSED", "REJECTED"], "default": "AUDIT_PASSED"}},
        "required": ["cooperation_id"]}, output_schema=_OUT,
))
register(Tool(
    name="marketing.check_cooperation_repeat", namespace=_NS, kind="query", read_only=True,
    title="确立合作触审(含查重)",
    description="确立合作提交前的触审/查重探测，返回 isAudit/auditLevel/isRepeat。",
    handler=_h_check_coop_repeat,
    input_schema={"type": "object", "properties": {
        "id": {"type": "integer"}, "plan_list": _PLAN, "fees": _FEES,
        "promotion_channel_id": {"type": "integer", "default": 1},
        "cooperation_code": {"type": "string"}}, "required": ["id"]}, output_schema=_OUT,
))
register(Tool(
    name="marketing.establish_cooperation", namespace=_NS, kind="action", read_only=False,
    title="提交确立合作",
    description="确立合作提交（planList 的 allotRatio 之和须=1；内部含瞬时错误重试）。",
    side_effects=["合作进入确立审批", "可能生成费用申请单"], preconditions=["已过触审"],
    handler=_h_establish_cooperation,
    input_schema={"type": "object", "properties": {
        "id": {"type": "integer"}, "plan_list": _PLAN, "fees": _FEES,
        "cooperation_code": {"type": "string"},
        "promotion_channel_id": {"type": "integer", "default": 1},
        "estimated_amount": {"type": "number", "default": 10}}, "required": ["id"]},
    output_schema=_OUT,
))


# --------------------------------------------------------------------------- #
# 寄样 / 出库 / 结算 / 反向
# --------------------------------------------------------------------------- #
def _h_send_audit(a: dict, c: ToolContext) -> ToolResult:
    d = _flow().send_audit(cooperation_id=a["cooperation_id"], send_num=a.get("send_num", 1),
                          auto_flag=a.get("auto_flag", False))
    return _probe(d)


def _h_send_commit(a: dict, c: ToolContext) -> ToolResult:
    d = _flow().send_commit(cooperation_id=a["cooperation_id"], send_num=a.get("send_num", 1),
                           auto_flag=a.get("auto_flag", False))
    return _envelope(data=d, key={"cooperationId": a["cooperation_id"]})


def _h_send_refresh(a: dict, c: ToolContext) -> ToolResult:
    return _envelope(data=_flow().send_update_order_status(send_id=a["send_id"]),
                     key={"sendId": a["send_id"]})


def _h_recharge_settlement(a: dict, c: ToolContext) -> ToolResult:
    flow = _flow()
    code = a.get("cooperation_code")
    if not code:
        code = (flow.cooperation_detail(cooperation_id=a["cooperation_id"]) or {}).get("cooperationCode")
    d = flow.recharge_settlement(cooperation_id=a["cooperation_id"],
                                 settlement_id=a.get("settlement_id"), cooperation_code=code)
    return _envelope(data=d, key={"cooperationId": a["cooperation_id"], "cooperationCode": code})


def _h_apply_flexible(a: dict, c: ToolContext) -> ToolResult:
    d = _flow().apply_flexible(cooperation_id=a["cooperation_id"], settlement_id=a["settlement_id"],
                               apply_amount=a["apply_amount"])
    return _envelope(data=d)


def _h_auto_stock_out(a: dict, c: ToolContext) -> ToolResult:
    d = _flow().auto_stock_out(delivery_code=a["delivery_code"], business_code=a["business_code"])
    return _envelope(data=d, key={"deliveryCode": a["delivery_code"]})


def _h_close_cooperation(a: dict, c: ToolContext) -> ToolResult:
    return _envelope(data=_flow().close_cooperation(cooperation_id=a["cooperation_id"]),
                     key={"cooperationId": a["cooperation_id"]})


register(Tool(
    name="marketing.send_audit", namespace=_NS, kind="query", read_only=True,
    title="寄样单触审", description="提交寄样前的触审探测，返回 isAudit/auditLevel/auditReason。",
    handler=_h_send_audit,
    input_schema={"type": "object", "properties": {
        "cooperation_id": {"type": "integer"}, "send_num": {"type": "integer", "default": 1},
        "auto_flag": {"type": "boolean", "default": False}}, "required": ["cooperation_id"]},
    output_schema=_OUT,
))
register(Tool(
    name="marketing.send_commit", namespace=_NS, kind="action", read_only=False,
    title="提交寄样单", description="真正提交寄样单（自动选仓 auto_flag=true / 人工选仓 false）。",
    side_effects=["新增寄样单", "库存占用/领用单联动"], preconditions=["合作单已生效"],
    handler=_h_send_commit,
    input_schema={"type": "object", "properties": {
        "cooperation_id": {"type": "integer"}, "send_num": {"type": "integer", "default": 1},
        "auto_flag": {"type": "boolean", "default": False}}, "required": ["cooperation_id"]},
    output_schema=_OUT,
))
register(Tool(
    name="marketing.send_refresh", namespace=_NS, kind="action", read_only=False,
    title="寄样单定时刷新", description="刷新寄样单状态（电商订单/发货单同步）。",
    side_effects=["寄样单状态刷新"], preconditions=["寄样单存在"],
    handler=_h_send_refresh,
    input_schema={"type": "object", "properties": {"send_id": {"type": "integer"}},
                  "required": ["send_id"]}, output_schema=_OUT,
))
register(Tool(
    name="marketing.recharge_settlement", namespace=_NS, kind="action", read_only=False,
    title="充值账扣结算", description="对已确立合作发起充值账扣结算（未给 cooperation_code 时自动查询）。",
    side_effects=["费用结算", "充值单扣减"], preconditions=["确立审批通过且费用单已生成"],
    handler=_h_recharge_settlement,
    input_schema={"type": "object", "properties": {
        "cooperation_id": {"type": "integer"}, "settlement_id": {"type": "integer"},
        "cooperation_code": {"type": "string"}}, "required": ["cooperation_id"]},
    output_schema=_OUT,
))
register(Tool(
    name="marketing.apply_flexible", namespace=_NS, kind="action", read_only=False,
    title="灵活用工结算", description="灵活用工方式结算（需 settlementId 与申请金额）。",
    side_effects=["费用结算", "灵活用工申请"], preconditions=["费用单就绪"],
    handler=_h_apply_flexible,
    input_schema={"type": "object", "properties": {
        "cooperation_id": {"type": "integer"}, "settlement_id": {"type": "integer"},
        "apply_amount": {"type": "number"}}, "required": ["cooperation_id", "settlement_id", "apply_amount"]},
    output_schema=_OUT,
))
register(Tool(
    name="marketing.auto_stock_out", namespace=_NS, kind="action", read_only=False,
    title="一键出库(wms)", description="对指定出库单执行一键出库。",
    side_effects=["出库", "finance_stock 减少"], preconditions=["出库单处于可出库状态"],
    handler=_h_auto_stock_out,
    input_schema={"type": "object", "properties": {
        "delivery_code": {"type": "string"}, "business_code": {"type": "string"}},
        "required": ["delivery_code", "business_code"]}, output_schema=_OUT,
))
register(Tool(
    name="marketing.close_cooperation", namespace=_NS, kind="action", read_only=False,
    title="取消合作(反向)", description="取消合作单。",
    side_effects=["合作取消", "关联单据联动"], preconditions=["合作单存在"],
    handler=_h_close_cooperation,
    input_schema={"type": "object", "properties": {"cooperation_id": {"type": "integer"}},
                  "required": ["cooperation_id"]}, output_schema=_OUT,
))
