# -*- coding: utf-8 -*-
"""营销工具（G0 其余只读）：商品/达人/合作/预算/库存/费用/充值单/寄样/领用/出库 等只读查询。

只读工具统一：`read_only=True, kind="query"`，出参走营销模块的统一信封。
（营销最基础 3 个只读工具见 marketing_tools.py）
"""
from __future__ import annotations

from app.services.tools.contract import Tool, ToolContext, ToolResult
from app.services.tools.marketing_tools import _envelope, _flow
from app.services.tools.registry import register

_NS = "marketing"
_PAGE = {"type": "object", "properties": {"page_num": {"type": "integer", "default": 1},
                                          "page_size": {"type": "integer", "default": 20}}}
_OUT = {"type": "object"}


def _rows(data, *keys) -> list:
    if isinstance(data, dict):
        for k in keys:
            if isinstance(data.get(k), list):
                return data[k]
        return []
    return data if isinstance(data, list) else []


def _h_kols(a: dict, c: ToolContext) -> ToolResult:
    d = _flow().kol_list(page_num=a.get("page_num", 1), page_size=a.get("page_size", 20))
    return _envelope(data=d, key={"count": len(_rows(d, "list"))})


def _h_cooperations(a: dict, c: ToolContext) -> ToolResult:
    d = _flow().cooperation_list(page_num=a.get("page_num", 1), page_size=a.get("page_size", 20))
    return _envelope(data=d, key={"count": len(_rows(d, "list"))})


def _h_coop_detail(a: dict, c: ToolContext) -> ToolResult:
    d = _flow().cooperation_detail(cooperation_id=a["cooperation_id"])
    return _envelope(data=d, key={"cooperationId": d.get("id"),
                                  "cooperationCode": d.get("cooperationCode"),
                                  "state": d.get("cooperationDisplayState")})


def _h_budget(a: dict, c: ToolContext) -> ToolResult:
    d = _flow().subplan_budget_usage(project_id=a["project_id"], user_id=a.get("user_id"))
    return _envelope(data=d)


def _h_stock(a: dict, c: ToolContext) -> ToolResult:
    d = _flow().stock_of(item_code=a.get("item_code"))
    return _envelope(data=d, key={k: d.get(k) for k in ("finance_stock", "available_stock", "occupy_stock")})


def _h_fee(a: dict, c: ToolContext) -> ToolResult:
    d = _flow().fee_page_list(settlement_status_front=a.get("settlement_status_front"),
                              page_num=a.get("page_num", 1), page_size=a.get("page_size", 20))
    return _envelope(data=d, key={"count": len(_rows(d, "list"))})


register(Tool(
    name="marketing.list_kols", namespace=_NS, kind="query", read_only=True,
    title="查询达人列表", description="分页查询达人列表，用于选择 kolId / kolPlatformAccountId。",
    handler=_h_kols, input_schema=_PAGE, output_schema=_OUT,
))
register(Tool(
    name="marketing.list_cooperations", namespace=_NS, kind="query", read_only=True,
    title="查询合作单/意向单列表", description="分页查询合作单/意向单列表（状态查询用）。",
    handler=_h_cooperations, input_schema=_PAGE, output_schema=_OUT,
))
register(Tool(
    name="marketing.get_cooperation_detail", namespace=_NS, kind="query", read_only=True,
    title="查询合作单详情", description="按 cooperationId 查合作单详情（状态/费用/计划）。只读。",
    handler=_h_coop_detail,
    input_schema={"type": "object", "properties": {"cooperation_id": {"type": "integer"}},
                  "required": ["cooperation_id"]}, output_schema=_OUT,
))
register(Tool(
    name="marketing.get_budget_usage", namespace=_NS, kind="query", read_only=True,
    title="查询子计划预算占用", description="查项目各子计划的预算总额与已用额度（跨系统一致校验用）。",
    handler=_h_budget,
    input_schema={"type": "object", "properties": {
        "project_id": {"type": "integer"}, "user_id": {"type": "integer"}},
        "required": ["project_id"]}, output_schema=_OUT,
))
register(Tool(
    name="marketing.get_stock", namespace=_NS, kind="query", read_only=True,
    title="查询库存(oms)", description="查商品库存三项：finance_stock / available_stock / occupy_stock。",
    handler=_h_stock, input_schema={"type": "object", "properties": {"item_code": {"type": "string"}}},
    output_schema=_OUT,
))
register(Tool(
    name="marketing.list_fee_records", namespace=_NS, kind="query", read_only=True,
    title="查询费用申请单/结算列表", description="按前台状态分页查费用申请单/结算列表（含 settlementId）。",
    handler=_h_fee,
    input_schema={"type": "object", "properties": {
        "settlement_status_front": {"type": "string"},
        "page_num": {"type": "integer", "default": 1},
        "page_size": {"type": "integer", "default": 20}}}, output_schema=_OUT,
))


def _h_recharge(a: dict, c: ToolContext) -> ToolResult:
    d = _flow().recharge_order_list(page_num=a.get("page_num", 1), page_size=a.get("page_size", 10))
    return _envelope(data=d, key={"count": len(_rows(d, "list"))})


def _h_send(a: dict, c: ToolContext) -> ToolResult:
    d = _flow().send_list(page_num=a.get("page_num", 1), page_size=a.get("page_size", 20))
    return _envelope(data=d, key={"count": len(_rows(d, "list"))})


def _h_expenses(a: dict, c: ToolContext) -> ToolResult:
    d = _flow().expenses_list(page_no=a.get("page_no", 1), page_size=a.get("page_size", 20),
                              time_status=a.get("time_status", "apply"))
    return _envelope(data=d, key={"count": len(_rows(d, "list"))})


def _h_take_orders(a: dict, c: ToolContext) -> ToolResult:
    d = _flow().take_page_list(page_no=a.get("page_no", 1), page_size=a.get("page_size", 10))
    return _envelope(data=d, key={"count": len(_rows(d, "list"))})


def _h_deliveries(a: dict, c: ToolContext) -> ToolResult:
    d = _flow().wms_delivery_page(no=a.get("no", 1), size=a.get("size", 50))
    return _envelope(data=d, key={"count": len(_rows(d, "list"))})


def _h_take_inventory(a: dict, c: ToolContext) -> ToolResult:
    d = _flow().take_inventory(code=a.get("code"))
    return _envelope(data=d, key={"count": len(_rows(d, "list"))})


register(Tool(
    name="marketing.list_recharge_orders", namespace=_NS, kind="query", read_only=True,
    title="查询充值单列表", description="分页查充值单（账扣结算关联，取消后应消失）。",
    handler=_h_recharge, input_schema=_PAGE, output_schema=_OUT,
))
register(Tool(
    name="marketing.list_send", namespace=_NS, kind="query", read_only=True,
    title="查询寄样单列表", description="分页查寄样单列表。",
    handler=_h_send, input_schema=_PAGE, output_schema=_OUT,
))
register(Tool(
    name="marketing.list_expenses", namespace=_NS, kind="query", read_only=True,
    title="查询费用申请单(FIMS)", description="查费用申请单（expenses_code=FY..，superior_code=合作单号），确立审批后异步生成。",
    handler=_h_expenses,
    input_schema={"type": "object", "properties": {
        "page_no": {"type": "integer", "default": 1},
        "page_size": {"type": "integer", "default": 20},
        "time_status": {"type": "string", "default": "apply"}}}, output_schema=_OUT,
))
register(Tool(
    name="marketing.list_take_orders", namespace=_NS, kind="query", read_only=True,
    title="查询领用单列表", description="分页查领用单（人工选仓寄样产生）。",
    handler=_h_take_orders,
    input_schema={"type": "object", "properties": {
        "page_no": {"type": "integer", "default": 1},
        "page_size": {"type": "integer", "default": 10}}}, output_schema=_OUT,
))
register(Tool(
    name="marketing.list_deliveries", namespace=_NS, kind="query", read_only=True,
    title="查询出库单状态(wms)", description="分页查出库单状态（含 delivery_sum_state，如 wait_wave）。",
    handler=_h_deliveries,
    input_schema={"type": "object", "properties": {
        "no": {"type": "integer", "default": 1},
        "size": {"type": "integer", "default": 50}}}, output_schema=_OUT,
))
register(Tool(
    name="marketing.list_take_inventory", namespace=_NS, kind="query", read_only=True,
    title="商品选择查询(eureka)", description="按商品编码查可选商品/库存（寄样选品用）。",
    handler=_h_take_inventory, input_schema={"type": "object", "properties": {"code": {"type": "string"}}},
    output_schema=_OUT,
))
