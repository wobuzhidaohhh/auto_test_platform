# -*- coding: utf-8 -*-
"""批发批退工具（批发）：pfpt 接口级语义工具，support 细粒度单步 OR 由链路工具组合。

每个工具的 raw.trace 含「真实请求体(入参) + HTTP/业务码 + 响应(出参)」，失败时用于报告定位。
"""
from __future__ import annotations

from app.services.tools.pfpt_common import reg, run_pfpt


# --------------------------------------------------------------------------- #
# 批发：基础 / 商品 / 提交 / 审批 / 列表 / 库存 / 快递 / 出库
# --------------------------------------------------------------------------- #
def _h_enum(a, c):
    return run_pfpt(lambda api, cfg, mod: (api.send_company_enum(), {}))


def _h_base_save(a, c):
    def fn(api, cfg, mod):
        send = cfg.SEND_COMPANY_STO if a.get("send") == "sto" else cfg.SEND_COMPANY_SELF
        resp = api.wholesale_base_save(send, delivery_date=a.get("delivery_date"))
        return resp, {"order_code": mod.extract_order_code(resp)}
    return run_pfpt(fn)


def _h_base_detail(a, c):
    def fn(api, cfg, mod):
        resp = api.wholesale_base_detail(a["order_code"])
        return resp, {"order_code": a["order_code"], **mod.pick_status(resp)}
    return run_pfpt(fn)


def _h_query_add_product(a, c):
    def fn(api, cfg, mod):
        resp = api.wholesale_query_add_product(a["order_code"])
        return resp, {"count": len(mod.extract_records(resp))}
    return run_pfpt(fn)


def _h_add_product(a, c):
    def fn(api, cfg, mod):
        codes = a.get("product_codes") or [cfg.TEST_PRODUCT_CODE]
        resp = api.wholesale_add_product(a["order_code"], codes)
        return resp, {"detail_code": mod.extract_detail_code(mod.extract_records(resp))}
    return run_pfpt(fn)


def _h_update_quantity(a, c):
    def fn(api, cfg, mod):
        resp = api.wholesale_update_quantity(a["order_code"], a["order_detail_code"],
                                             int(a["quantity"]), check=a.get("check", True))
        return resp, {}
    return run_pfpt(fn)


def _h_detail_list(a, c):
    def fn(api, cfg, mod):
        resp = api.wholesale_detail_list(a["order_code"], a.get("keyword"))
        return resp, {"count": len(mod.extract_records(resp))}
    return run_pfpt(fn)


def _h_commit(a, c):
    def fn(api, cfg, mod):
        from pfpt import payloads
        send = cfg.SEND_COMPANY_STO if a.get("send") == "sto" else cfg.SEND_COMPANY_SELF
        base = payloads.wholesale_base(send)
        resp = api.wholesale_commit(base, a["order_code"], int(a.get("version", 0)))
        return resp, {"order_code": a["order_code"]}
    return run_pfpt(fn)


reg("pfpt.send_company_enum", "发货方式枚举", _h_enum, read_only=True,
    description="查询批发可选发货方式（自提/申通等）。")
reg("pfpt.wholesale.base_save", "批发-基本信息保存(建单)", _h_base_save, read_only=False, kind="action",
    props={"send": {"type": "string", "enum": ["self", "sto"], "default": "self"},
           "delivery_date": {"type": "string"}},
    side_effects=["新增一张批发单(草稿)"], preconditions=["OMS 凭证已配置"],
    description="保存批发基本信息，返回 order_code(WS...)。send: self=自提 / sto=申通。")
reg("pfpt.wholesale.base_detail", "批发-基本信息详情/状态", _h_base_detail, read_only=True,
    props={"order_code": {"type": "string"}}, required=["order_code"],
    description="按 order_code 查批发单详情与状态(status/status_name/oms_order_code)。")
reg("pfpt.wholesale.query_add_product", "批发-可售商品列表", _h_query_add_product, read_only=True,
    props={"order_code": {"type": "string"}}, required=["order_code"],
    description="查可添加的商品列表。")
reg("pfpt.wholesale.add_product", "批发-添加商品", _h_add_product, read_only=False, kind="action",
    props={"order_code": {"type": "string"},
           "product_codes": {"type": "array", "items": {"type": "string"}}},
    required=["order_code"], side_effects=["批发单新增商品明细(默认测试商品)"],
    description="给批发单加商品，返回 detail_code。product_codes 不传则用默认测试商品。")
reg("pfpt.wholesale.update_quantity", "批发-修改商品数量", _h_update_quantity, read_only=False, kind="action",
    props={"order_code": {"type": "string"}, "order_detail_code": {"type": "string"},
           "quantity": {"type": "integer"}, "check": {"type": "boolean", "default": True}},
    required=["order_code", "order_detail_code", "quantity"],
    side_effects=["修改批发明细数量（check=false 时用于超库存负向测试）"],
    description="改明细数量；check=false 不校验业务码，用于「超库存」负向验证。")
reg("pfpt.wholesale.detail_list", "批发-明细列表", _h_detail_list, read_only=True,
    props={"order_code": {"type": "string"}, "keyword": {"type": "string"}},
    required=["order_code"], description="查批发单明细列表。")
reg("pfpt.wholesale.commit", "批发-提交单据", _h_commit, read_only=False, kind="action",
    props={"order_code": {"type": "string"},
           "send": {"type": "string", "enum": ["self", "sto"], "default": "self"},
           "version": {"type": "integer", "default": 0}},
    required=["order_code"], side_effects=["提交批发单进入待审核", "占用库存(available-、occupy+)"],
    description="提交批发单（内部按 send 重建基本信息体）。")


def _h_change_status(a, c):
    def fn(api, cfg, mod):
        resp = api.wholesale_change_status(a["order_code"], a.get("operation", "pass"),
                                           audit_opinion=a.get("audit_opinion"))
        return resp, {}
    return run_pfpt(fn)


def _h_list_page(a, c):
    def fn(api, cfg, mod):
        resp = api.wholesale_list_page(int(a.get("page_number", 1)), int(a.get("page_size", 100)))
        return resp, {"count": len(mod.extract_records(resp))}
    return run_pfpt(fn)


def _h_stock(a, c):
    def fn(api, cfg, mod):
        code = a.get("product_code") or a.get("item_code") or cfg.TEST_PRODUCT_CODE
        resp = api.stock_query(code)
        st = mod.extract_stock(resp, code)
        raw = st.get("raw") or {}
        return resp, {"queried_code": code, "item_code": raw.get("item_code"),
                      "product_code": raw.get("product_code"),
                      "finance_stock": st.get("finance_stock"),
                      "available_stock": st.get("available_stock"),
                      "occupy_stock": st.get("occupy_stock")}
    return run_pfpt(fn)


def _h_query_express(a, c):
    def fn(api, cfg, mod):
        return api.query_express(a["bill_code"], int(a.get("warehouse_id", cfg.WAREHOUSE_ID))), {}
    return run_pfpt(fn)


def _h_express_release(a, c):
    def fn(api, cfg, mod):
        return api.express_release(a["bill_code"], int(a.get("warehouse_id", cfg.WAREHOUSE_ID))), {}
    return run_pfpt(fn)


def _h_order_vo(a, c):
    return run_pfpt(lambda api, cfg, mod: (api.order_vo(a["order_code"]), {}))


def _h_auto_stock_out(a, c):
    def fn(api, cfg, mod):
        return api.auto_stock_out(a["delivery_code"], a["business_code"], check=a.get("check", True)), {}
    return run_pfpt(fn)


def _h_delivery_page(a, c):
    def fn(api, cfg, mod):
        resp = api.delivery_order_page(no=int(a.get("no", 1)), size=int(a.get("size", 50)))
        return resp, {"count": len(mod.extract_records(resp))}
    return run_pfpt(fn)


reg("pfpt.wholesale.change_status", "批发-状态流转(审批/拒绝/作废/关闭)", _h_change_status,
    read_only=False, kind="action",
    props={"order_code": {"type": "string"},
           "operation": {"type": "string", "enum": ["pass", "refuse", "cancel", "close"], "default": "pass"},
           "audit_opinion": {"type": "string"}}, required=["order_code"],
    side_effects=["变更批发单状态（pass=审核通过并生成 EO；refuse/cancel/close 影响库存）"],
    description="批发单状态流转。pass 审批通过(生成 EO)、refuse 拒绝(立即回滚库存)、cancel 作废、close 关闭。")
reg("pfpt.wholesale.list_page", "批发-列表查询", _h_list_page, read_only=True,
    props={"page_number": {"type": "integer", "default": 1}, "page_size": {"type": "integer", "default": 100}},
    description="分页查批发单列表。")
reg("pfpt.stock.query", "库存查询(批发前后对比用)", _h_stock, read_only=True,
    props={"product_code": {"type": "string"}, "item_code": {"type": "string"}},
    description="查商品库存三项(finance/available/occupy)。**前后对比请用 product_code(默认 6306790100125)**；"
                "item_code 会聚合多变体，勿用于前后对比。")
reg("pfpt.express.query", "出库-查看快递单号(放行感知)", _h_query_express, read_only=True,
    props={"bill_code": {"type": "string"}, "warehouse_id": {"type": "integer"}}, required=["bill_code"],
    description="查快递单号放行时间（冷静期放行感知，出库前用）。")
reg("pfpt.express.release", "出库-获取订单号(放行)", _h_express_release, read_only=False, kind="action",
    props={"bill_code": {"type": "string"}, "warehouse_id": {"type": "integer"}}, required=["bill_code"],
    side_effects=["预约/放行快递单号，使其可被一键出库"],
    description="获取/放行快递单号（出库前必须，否则返回未预约不允许出库）。")
reg("pfpt.order_vo", "订单详情(批发/退货)", _h_order_vo, read_only=True,
    props={"order_code": {"type": "string"}}, required=["order_code"],
    description="按订单号(EO...)查订单详情。")
reg("pfpt.stock_out.auto", "出库-一键出库", _h_auto_stock_out, read_only=False, kind="action",
    props={"delivery_code": {"type": "string"}, "business_code": {"type": "string"},
           "check": {"type": "boolean", "default": True}},
    required=["delivery_code", "business_code"], side_effects=["出库", "finance_stock 减少"],
    description="对出库单执行一键出库。check=false 用于「冷静期未放行」等非致命返回。")
reg("pfpt.delivery.page", "出库-出库单状态查询", _h_delivery_page, read_only=True,
    props={"no": {"type": "integer", "default": 1}, "size": {"type": "integer", "default": 50}},
    description="查出库单列表/状态（含 delivery_state / order_code_list / channel_order_code_list）。")
