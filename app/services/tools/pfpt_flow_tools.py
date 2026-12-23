# -*- coding: utf-8 -*-
"""批发批退工具（链路/整体执行）：按 stage 跑完整或部分流程，返回结构化 ctx + 每步结果 + 请求 trace。

stage：probe(建单→审批) / wholesale(到出库) / return(批退含销退) / full(全流程) /
       out(对已有单补出库) / branch(作废/拒绝/关闭) / inbound(批退→核销→入库) / tail(售后→入库)。
"""
from __future__ import annotations

import time
from datetime import datetime

from app.services.tools.contract import ToolResult
from app.services.tools.pfpt_common import _pfpt, _trace, reg

_CTX_KEYS = ("order_code", "detail_code", "eo_order_code", "pc_bill_code", "delivery_code",
             "return_order_code", "return_detail_code", "after_sales_order_code", "courier_number",
             "notice_order_code", "box_no", "stock_before", "stock_after_commit", "stock_after_out")

_CHAIN_PROPS = {
    "send": {"type": "string", "enum": ["self", "sto"], "default": "self"},
    "quantity": {"type": "integer", "default": 2},
    "courier_number": {"type": "string", "description": "退货快递单号，默认按时间戳生成"},
    "out_wait": {"type": "number", "default": 0, "description": "出库冷静期放行等待秒数"},
    "order_code": {"type": "string", "description": "续跑：已有批发单(WS...)"},
    "eo": {"type": "string", "description": "续跑：已有订单(EO...)"},
    "pc": {"type": "string"}, "wo": {"type": "string"},
    "return_order_code": {"type": "string", "description": "续跑：已有批退单(WR...)"},
    "box_no": {"type": "string"},
}


def _run_stage(stage: str, a: dict) -> ToolResult:
    try:
        mod, cfg = _pfpt()
    except Exception as exc:  # noqa: BLE001
        return ToolResult(ok=False, error=f"{type(exc).__name__}: {exc}")
    try:
        cfg.require_configured()
    except Exception as exc:  # noqa: BLE001
        return ToolResult(ok=False, error=str(exc))

    from pfpt import flow as F  # noqa: PLC0415

    if stage not in F.STAGES:
        return ToolResult(ok=False, error=f"未知 stage={stage}，可选: {', '.join(F.STAGES)}")

    send_info = cfg.SEND_COMPANY_STO if a.get("send") == "sto" else cfg.SEND_COMPANY_SELF
    ctx = {"send": send_info, "quantity": int(a.get("quantity", 2)),
           "courier_number": a.get("courier_number") or f"SF{datetime.now():%Y%m%d%H%M%S}",
           "out_wait": float(a.get("out_wait", 0) or 0)}
    for k, src in (("order_code", a.get("order_code")), ("eo_order_code", a.get("eo")),
                   ("pc_bill_code", a.get("pc")), ("delivery_code", a.get("wo")),
                   ("return_order_code", a.get("return_order_code")), ("box_no", a.get("box_no"))):
        if src:
            ctx[k] = src

    inst = mod.PfptApi()
    steps: list[dict] = []
    failed: str | None = None
    try:
        for fn in F.STAGES[stage]:
            try:
                fn(inst, ctx)
                steps.append({"step": fn.__name__, "ok": True})
            except Exception as exc:  # noqa: BLE001  单个步骤失败即停并记录
                failed = fn.__name__
                steps.append({"step": fn.__name__, "ok": False, "error": f"{type(exc).__name__}: {exc}"})
                break
        data = {k: ctx.get(k) for k in _CTX_KEYS if ctx.get(k) is not None}
        return ToolResult(ok=failed is None, data=data, steps=steps,
                          error=(f"步骤 {failed} 失败" if failed else None),
                          raw={"stage": stage, "trace": _trace(inst, n=12)})
    finally:
        try:
            inst.client.close()
        except Exception:  # noqa: BLE001
            pass


def _chain(stage: str, title: str, *, description: str, side_effects=None, preconditions=None):
    def _handler(a, c):
        return _run_stage(stage, a)
    reg(f"pfpt.flow.{stage}", title, _handler, read_only=False, kind="chain",
        props=dict(_CHAIN_PROPS), side_effects=side_effects or ["真实创建/变更业务单据"],
        preconditions=preconditions or ["测试环境 OMS/WMS 凭证已配置"],
        description=description)


_chain("probe", "链路-只建单到审批(定位用)", side_effects=["新增批发单并审批"],
       description="只做 库存基线→建单→加商品→提交→审批，并打印各类单号，用于定位。")
_chain("wholesale", "链路-批发(建单→审批→出库)", side_effects=["批发全链：建单/提交/审批/出库"],
       description="跑到批发出库：库存基线→建单→商品→提交→审批→列表→出库。")
_chain("return", "链路-批退(含销退→入库)", side_effects=["批退全链：建单/提交/审批/销退/到货/入库"],
       description="批退全链：退货建单→提交→审批→售后→销退→到货通知→入库→校验。")
_chain("full", "链路-批发批退全流程", side_effects=["批发+批退整链真实造数"],
       description="完整链路：批发(建单→审批→出库)→批退(建单→审批)→销退→到货→入库→校验。")
_chain("out", "链路-对已有单补做出库", side_effects=["出库", "需提供 order_code/eo/wo"],
       description="对已有批发/出库单补做一键出库（冷静期放行后）。需传 order_code 或 wo。")
_chain("branch", "链路-批发单分支(作废/拒绝/关闭)", side_effects=["创建并作废/拒绝/关闭批发单，观察库存回滚"],
       description="批发单分支流转：作废(cancel)/审核拒绝(refuse)/关闭(close)，含库存回滚观察。")
_chain("inbound", "链路-批退→核销→入库", side_effects=["对已有批退单做入库"],
       description="对已有批退单做销退→核销→入库。需传 return_order_code（及批退时填的 courier_number）。")
_chain("tail", "链路-售后→销退→到货→入库(尾段)", side_effects=["售后/销退/到货/入库"],
       description="批退尾段：售后单→提交销退→到货通知→入库→校验。")


# --------------------------------------------------------------------------- #
# 专用：批发单提交后是否扣库存（确定性最小链路，前后同口径 product_code）
# --------------------------------------------------------------------------- #
def _h_check_commit_deduct_stock(a, c) -> ToolResult:
    try:
        mod, cfg = _pfpt()
    except Exception as exc:  # noqa: BLE001
        return ToolResult(ok=False, error=f"{type(exc).__name__}: {exc}")
    try:
        cfg.require_configured()
    except Exception as exc:  # noqa: BLE001
        return ToolResult(ok=False, error=str(exc))

    from pfpt import payloads  # noqa: PLC0415

    code = a.get("product_code") or cfg.TEST_PRODUCT_CODE
    q = int(a.get("quantity", 1))
    send = cfg.SEND_COMPANY_STO if a.get("send") == "sto" else cfg.SEND_COMPANY_SELF
    inst = mod.PfptApi()
    steps: list[dict] = []

    def step(name, fn):
        try:
            out = fn()
            steps.append({"step": name, "ok": True})
            return out
        except Exception as exc:  # noqa: BLE001
            steps.append({"step": name, "ok": False, "error": f"{type(exc).__name__}: {exc}"})
            raise

    try:
        before = mod.extract_stock(step("stock_before", lambda: inst.stock_query(code)), code)
        order_code = mod.extract_order_code(step("base_save", lambda: inst.wholesale_base_save(send)))
        add = step("add_product", lambda: inst.wholesale_add_product(order_code, [code]))
        detail_code = mod.extract_detail_code(mod.extract_records(add))
        step("update_quantity", lambda: inst.wholesale_update_quantity(order_code, detail_code, q))
        step("commit", lambda: inst.wholesale_commit(payloads.wholesale_base(send), order_code, 0))
        time.sleep(1)
        after = mod.extract_stock(step("stock_after", lambda: inst.stock_query(code)), code)

        d_avail = (after.get("available_stock") or 0) - (before.get("available_stock") or 0)
        d_occupy = (after.get("occupy_stock") or 0) - (before.get("occupy_stock") or 0)
        passed = (d_avail == -q and d_occupy == q)
        data = {
            "product_code": code, "quantity": q, "order_code": order_code, "detail_code": detail_code,
            "before": {k: before.get(k) for k in ("finance_stock", "available_stock", "occupy_stock")},
            "after": {k: after.get(k) for k in ("finance_stock", "available_stock", "occupy_stock")},
            "delta": {"available_stock": d_avail, "occupy_stock": d_occupy},
            "expected": {"available_stock": -q, "occupy_stock": q},
            "passed": passed,
            "verdict": ("提交后已扣库存（available -{}，occupy +{}），符合预期".format(q, q) if passed
                        else "提交后库存变化与预期不符，疑似缺陷"),
        }
        return ToolResult(ok=True, data=data, steps=steps,
                          key={"order_code": order_code, "passed": passed,
                               "available_delta": d_avail, "occupy_delta": d_occupy},
                          raw={"trace": _trace(inst, n=12)})
    except Exception as exc:  # noqa: BLE001
        return ToolResult(ok=False, error=str(exc), steps=steps, raw={"trace": _trace(inst, n=12)})
    finally:
        try:
            inst.client.close()
        except Exception:  # noqa: BLE001
            pass


reg("pfpt.wholesale.check_commit_deduct_stock", "批发-提交后是否扣库存(一键验证)",
    _h_check_commit_deduct_stock, read_only=False, kind="chain",
    props={"product_code": {"type": "string"}, "quantity": {"type": "integer", "default": 1},
           "send": {"type": "string", "enum": ["self", "sto"], "default": "self"}},
    side_effects=["建一张批发单、加商品、提交（真实造数，仅少量）"],
    preconditions=["OMS 凭证已配置"],
    description="确定性验证「批发单提交后是否扣库存」：查基线→建单→提交→再查(同一 product_code 口径)→对比，"
                "返回 before/after/delta/expected/passed 与每步结果。用于「批发一个、看提交后是否扣库存」。")
