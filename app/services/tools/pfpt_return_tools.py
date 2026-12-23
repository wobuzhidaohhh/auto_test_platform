# -*- coding: utf-8 -*-
"""批发批退工具（批退 + 通用）：批退建单/商品/提交/审批/列表；以及「任意接口原始调用」与接口清单。"""
from __future__ import annotations

from datetime import datetime

from app.services.tools.pfpt_common import reg, run_pfpt


# --------------------------------------------------------------------------- #
# 批退（退货）
# --------------------------------------------------------------------------- #
def _h_return_base_save(a, c):
    def fn(api, cfg, mod):
        courier = a.get("courier_number") or f"SF{datetime.now():%Y%m%d%H%M%S}"
        resp = api.return_base_save(courier)
        return resp, {"return_order_code": mod.extract_return_order_code(resp), "courier_number": courier}
    return run_pfpt(fn)


def _h_return_detail(a, c):
    def fn(api, cfg, mod):
        resp = api.return_detail(a["return_order_code"])
        return resp, {"return_order_code": a["return_order_code"], **mod.pick_status(resp)}
    return run_pfpt(fn)


def _h_return_candidate(a, c):
    def fn(api, cfg, mod):
        resp = api.return_candidate_page(a["return_order_code"])
        return resp, {"count": len(mod.extract_records(resp))}
    return run_pfpt(fn)


def _h_return_add_product(a, c):
    def fn(api, cfg, mod):
        codes = a.get("product_code_list") or [cfg.TEST_PRODUCT_CODE]
        resp = api.return_add_product(a["return_order_code"], codes)
        return resp, {}
    return run_pfpt(fn)


def _h_return_detail_list(a, c):
    def fn(api, cfg, mod):
        resp = api.return_detail_list(a["return_order_code"], a.get("keyword", ""))
        return resp, {"count": len(mod.extract_records(resp))}
    return run_pfpt(fn)


def _h_return_update_quantity(a, c):
    def fn(api, cfg, mod):
        resp = api.return_update_quantity(a["return_order_code"], a["return_detail_code"],
                                          int(a["quantity"]), check=a.get("check", True))
        return resp, {}
    return run_pfpt(fn)


def _h_return_commit(a, c):
    def fn(api, cfg, mod):
        resp = api.return_commit(a["return_order_code"], a["courier_number"])
        return resp, {}
    return run_pfpt(fn)


def _h_return_change_status(a, c):
    def fn(api, cfg, mod):
        resp = api.return_change_status(a["return_order_code"], a.get("operation", "pass"))
        return resp, {}
    return run_pfpt(fn)


def _h_return_list_page(a, c):
    def fn(api, cfg, mod):
        resp = api.return_list_page(int(a.get("page_number", 1)), int(a.get("page_size", 100)))
        return resp, {"count": len(mod.extract_records(resp))}
    return run_pfpt(fn)


reg("pfpt.return.base_save", "批退-基本信息保存(建单)", _h_return_base_save, read_only=False, kind="action",
    props={"courier_number": {"type": "string"}},
    side_effects=["新增一张批退单(WR...)"], description="批退建单，返回 return_order_code(WR...)。不传快递号则自动生成。")
reg("pfpt.return.detail", "批退-详情/状态", _h_return_detail, read_only=True,
    props={"return_order_code": {"type": "string"}}, required=["return_order_code"],
    description="查批退单详情与状态。")
reg("pfpt.return.candidate_page", "批退-可退商品列表", _h_return_candidate, read_only=True,
    props={"return_order_code": {"type": "string"}}, required=["return_order_code"],
    description="查可退商品列表。")
reg("pfpt.return.add_product", "批退-添加商品", _h_return_add_product, read_only=False, kind="action",
    props={"return_order_code": {"type": "string"},
           "product_code_list": {"type": "array", "items": {"type": "string"}}},
    required=["return_order_code"], side_effects=["批退单新增退货商品明细"],
    description="给批退单添加退货商品。")
reg("pfpt.return.detail_list", "批退-明细列表", _h_return_detail_list, read_only=True,
    props={"return_order_code": {"type": "string"}, "keyword": {"type": "string"}},
    required=["return_order_code"], description="查批退明细列表（取 return_detail_code）。")
reg("pfpt.return.update_quantity", "批退-修改退货数量", _h_return_update_quantity, read_only=False, kind="action",
    props={"return_order_code": {"type": "string"}, "return_detail_code": {"type": "string"},
           "quantity": {"type": "integer"}, "check": {"type": "boolean", "default": True}},
    required=["return_order_code", "return_detail_code", "quantity"],
    side_effects=["修改退货数量（check=false 用于超额退负向）"],
    description="改退货数量；check=false 用于「超额退」负向验证。")
reg("pfpt.return.commit", "批退-提交审批", _h_return_commit, read_only=False, kind="action",
    props={"return_order_code": {"type": "string"}, "courier_number": {"type": "string"}},
    required=["return_order_code", "courier_number"],
    side_effects=["提交批退单进入待审核"], description="提交批退单（需退货快递单号）。")
reg("pfpt.return.change_status", "批退-审批通过", _h_return_change_status, read_only=False, kind="action",
    props={"return_order_code": {"type": "string"},
           "operation": {"type": "string", "enum": ["pass"], "default": "pass"}},
    required=["return_order_code"], side_effects=["批退审批通过(生成售后单)"],
    description="批退审批通过。")
reg("pfpt.return.list_page", "批退-列表查询", _h_return_list_page, read_only=True,
    props={"page_number": {"type": "integer", "default": 1}, "page_size": {"type": "integer", "default": 100}},
    description="分页查批退单列表（看 status_name）。")


# --------------------------------------------------------------------------- #
# 通用：接口清单 + 任意接口原始调用（兜底，覆盖全部 34 接口）
# --------------------------------------------------------------------------- #
def _h_list_endpoints(a, c):
    def fn(api, cfg, mod):
        regs = {k: {"base": v[0], "path": v[1], "auth": v[2]} for k, v in cfg.ENDPOINTS.items()}
        return {"endpoints": regs}, {"count": len(regs)}
    return run_pfpt(fn)


def _h_raw_call(a, c):
    def fn(api, cfg, mod):
        ep = a["endpoint"]
        if ep not in cfg.ENDPOINTS:
            raise ValueError(f"接口未登记: {ep}（只能调用已登记接口，清单见 pfpt.list_endpoints）")
        resp = api.client.call(ep, a.get("payload") or {}, check=a.get("check", True))
        return resp, {}
    return run_pfpt(fn)


reg("pfpt.list_endpoints", "批发批退-接口清单", _h_list_endpoints, read_only=True,
    description="列出批发批退全部接口登记（name/base/path/auth），配合 pfpt.raw_call 使用。")
reg("pfpt.raw_call", "批发批退-任意接口原始调用(兜底)", _h_raw_call, read_only=True,
    props={"endpoint": {"type": "string"}, "payload": {"type": "object"},
           "check": {"type": "boolean", "default": True}}, required=["endpoint"],
    description="按接口登记名(endpoint) + 原始 payload 调用，覆盖所有接口；check=false 不校验业务码。")


def _h_list_cases(a, c):
    def fn(api, cfg, mod):
        from pfpt import cases
        cols = list(getattr(cases, "COLUMNS", []))
        rows = []
        for cs in getattr(cases, "CASES", []):
            rows.append({k: cs.get(k) for k in
                         ("用例编号", "模块", "类型", "规则/场景", "触发接口", "入参(关键字段)", "预期结果")})
        return {"count": len(rows), "columns": cols, "cases": rows}, {"count": len(rows)}
    return run_pfpt(fn)


reg("pfpt.list_cases", "批发批退-已测用例清单(回归脚本)", _h_list_cases, read_only=True, kind="query",
    description="读取批发批退回归脚本里【已编写的测试用例清单】（编号/模块/规则/触发接口/入参/预期），"
                "用于「漏测分析」：与产品经理给出的业务规则/状态/接口逐条比对，找未覆盖项。")

