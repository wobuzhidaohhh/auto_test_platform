# -*- coding: utf-8 -*-
"""批发批退工具（售后 / 销退 / 入库）：批退后的售后单、销退提交、到货通知与按箱入库。"""
from __future__ import annotations

from app.services.tools.pfpt_common import reg, run_pfpt


def _h_after_sales_detail(a, c):
    def fn(api, cfg, mod):
        resp = api.after_sales_detail(a["after_sales_order_code"])
        return resp, {"after_sales_order_code": a["after_sales_order_code"]}
    return run_pfpt(fn)


def _h_after_sales_page(a, c):
    def fn(api, cfg, mod):
        resp = api.after_sales_page_list(int(a.get("page_no", 1)), int(a.get("page_size", 50)),
                                        logistics_code=a.get("logistics_code"), code=a.get("code"))
        return resp, {"count": len(mod.extract_records(resp))}
    return run_pfpt(fn)


def _h_inspection_express(a, c):
    def fn(api, cfg, mod):
        kw = {}
        if a.get("quantity") is not None:
            kw["quantity"] = int(a["quantity"])
        if a.get("box_no"):
            kw["box_no"] = a["box_no"]
        resp = api.return_inspection_express(a["express_code"], check=a.get("check", True), **kw)
        return resp, {}
    return run_pfpt(fn)


def _h_sale_return_create(a, c):
    def fn(api, cfg, mod):
        return api.sale_return_create(a["code"], a["user_send_code"]), {}
    return run_pfpt(fn)


def _h_inspect_query(a, c):
    def fn(api, cfg, mod):
        resp = api.inspect_query(no=int(a.get("no", 1)), size=int(a.get("size", 50)))
        return resp, {"count": len(mod.extract_records(resp))}
    return run_pfpt(fn)


def _h_delivery_notice(a, c):
    def fn(api, cfg, mod):
        resp = api.delivery_notice_page(no=int(a.get("no", 1)), size=int(a.get("size", 50)),
                                        notice_order_code=a.get("notice_order_code", ""),
                                        biz_order_code=a.get("biz_order_code", ""))
        return resp, {"count": len(mod.extract_records(resp))}
    return run_pfpt(fn)


def _h_stock_package(a, c):
    def fn(api, cfg, mod):
        resp = api.stock_package_query(a["send_code"])
        return resp, {"count": len(mod.extract_records(resp))}
    return run_pfpt(fn)


def _h_return_goods_express(a, c):
    return run_pfpt(lambda api, cfg, mod: (api.return_goods_express_query(a["express_code"]), {}))


def _h_confirm_receipt(a, c):
    def fn(api, cfg, mod):
        return api.confirm_receipt_by_box(a["box_no"], check=a.get("check", True)), {}
    return run_pfpt(fn)


reg("pfpt.after_sales.detail", "售后-售后单详情", _h_after_sales_detail, read_only=True,
    props={"after_sales_order_code": {"type": "string"}}, required=["after_sales_order_code"],
    description="按售后单号(RS...)查售后单详情。")
reg("pfpt.after_sales.page_list", "售后-售后单列表", _h_after_sales_page, read_only=True,
    props={"logistics_code": {"type": "string"}, "code": {"type": "string"},
           "page_no": {"type": "integer", "default": 1}, "page_size": {"type": "integer", "default": 50}},
    description="查售后单列表；可按快递单号 logistics_code 或 ERP 订单号 code 定位。")
reg("pfpt.sales_return.inspection_express", "销退-提交销退", _h_inspection_express, read_only=False, kind="action",
    props={"express_code": {"type": "string"}, "quantity": {"type": "integer"},
           "box_no": {"type": "string"}, "check": {"type": "boolean", "default": True}},
    required=["express_code"], side_effects=["提交销退(生成到货通知单 DH...)"],
    description="提交销退（express_code=批退时填的快递单号）。check=false 用于超量等负向。")
reg("pfpt.sales_return.create", "销退-关联订单", _h_sale_return_create, read_only=False, kind="action",
    props={"code": {"type": "string"}, "user_send_code": {"type": "string"}},
    required=["code", "user_send_code"], side_effects=["销退关联批发订单(EO...)"],
    description="关联订单：code=批发订单号(EO...)，user_send_code=快递单号。")
reg("pfpt.inspect.query", "销退-销退查询", _h_inspect_query, read_only=True,
    props={"no": {"type": "integer", "default": 1}, "size": {"type": "integer", "default": 50}},
    description="销退之后查询（出现 notice_order_code=DH... 即生成到货通知单）。")
reg("pfpt.delivery_notice.page", "入库-到货通知单列表", _h_delivery_notice, read_only=True,
    props={"notice_order_code": {"type": "string"}, "biz_order_code": {"type": "string"},
           "no": {"type": "integer", "default": 1}, "size": {"type": "integer", "default": 50}},
    description="查到货通知单列表(DH...)。")
reg("pfpt.stock_package.query", "入库-退货包裹查询", _h_stock_package, read_only=True,
    props={"send_code": {"type": "string"}}, required=["send_code"],
    description="按快递单号(send_code)查退货包裹（关联订单前用）。")
reg("pfpt.return_goods_express.query", "入库-按快递匹配原到货单", _h_return_goods_express, read_only=True,
    props={"express_code": {"type": "string"}}, required=["express_code"],
    description="按快递单号匹配原快递/原到货通知单（同一快递多箱分批入库时用）。")
reg("pfpt.confirm_receipt_by_box", "入库-按箱号入库", _h_confirm_receipt, read_only=False, kind="action",
    props={"box_no": {"type": "string"}, "check": {"type": "boolean", "default": True}},
    required=["box_no"], side_effects=["按箱号入库(库存/到货单状态变更)"],
    description="按箱号(销退时填的 box_no)确认入库。")
