# -*- coding: utf-8 -*-
"""把批发批退(pfpt)与营销(marketing)链路，按域拆分录入「快照链路管理」。

- 不改表结构；每条链 = 一个 business_code，节点为接口序列（含入参模板/param_map/说明）。
- 幂等：同 business_code 已存在则跳过，可反复运行。
- 说明：执行引擎单 base_url，故**按域拆链**；跨步骤动态字段用 param_map(prev / steps[i])，
  个别异步/需人工准备的字段在描述里标注。

运行：python scripts/seed_snapshot_chains.py
"""
import pathlib
import sys
from datetime import datetime

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient  # noqa: E402

from app.core.config import settings  # noqa: E402
from app.main import app  # noqa: E402

for _p in (settings.PFPT_AUTOTEST_PATH, settings.MARKETING_AUTOTEST_PATH):
    if _p and _p not in sys.path:
        sys.path.insert(0, _p)

TS = datetime.now().strftime("%m%d%H%M%S")
W = "/erp-sale-wholesale-order-server/wholesale"


def nd(sort: int, desc: str, method: str, api_path: str, body=None, param_map=None,
       base_url=None, headers=None) -> dict:
    return {"sort": sort, "description": desc, "method": method, "api_path": api_path,
            "request_body": body, "param_map": param_map, "base_url": base_url, "headers": headers}


# =========================================================================== #
# 批发批退（pfpt）——OMS
# =========================================================================== #
def pfpt_oms_wholesale_chain() -> dict:
    from pfpt import payloads as PP
    from pfpt import settings as PC
    base = PP.wholesale_base(PC.SEND_COMPANY_SELF)
    commit_body = dict(base)
    commit_body.update({"order_code": None, "version": 0})
    oc = {"order_code": "steps[0].data"}          # 建单返回 order_code(WS...) 传给下游
    nodes = [
        nd(1, "批发-基本信息保存(建单,返回WS...)", "POST", f"{W}/order/base-info/save", base),
        nd(2, "批发-基本信息详情", "POST", f"{W}/order/base-info/detail",
           {"order_code": None}, {"order_code": "prev.data"}),
        nd(3, "批发-可售商品列表", "POST", f"{W}/order/detail/query-add-product",
           {"order_code": None, "keyword": None, "page_no": 1, "page_size": 50}, oc),
        nd(4, "批发-添加商品", "POST", f"{W}/order/detail/add-product",
           {"order_code": None, "operator_id": PC.OPERATOR_ID, "operator_name": PC.OPERATOR_NAME,
            "product_codes": [PC.TEST_PRODUCT_CODE]}, oc),
        nd(5, "批发-明细列表(取 detail_code)", "POST", f"{W}/order/detail/list",
           {"order_code": None, "keyword": None}, oc),
        nd(6, "批发-修改数量(需手工填 order_detail_code)", "POST", f"{W}/order/detail/update-quantity",
           {"order_code": None, "operator_id": PC.OPERATOR_ID, "operator_name": PC.OPERATOR_NAME,
            "order_detail_code": None, "quantity": 2}, oc),
        nd(7, "批发-提交单据", "POST", f"{W}/order/base-info/commit", commit_body, oc),
        nd(8, "批发-审批通过(生成EO...)", "POST", f"{W}/order/change-status",
           {"order_code": None, "operator_id": PC.OPERATOR_ID, "operator_name": PC.OPERATOR_NAME,
            "operation": "pass"}, oc),
        nd(9, "批发-列表查询", "POST", f"{W}/order/list/page", PP.order_list_page()),
    ]
    return {"chain_name": "批发-OMS(建单→提交→审批→列表)", "business_code": "pfpt-oms-wholesale",
            "description": "批发批退-OMS域：批发建单→加商品→提交→审批。跨步字段用 param_map；改数量需手工补 detail_code。",
            "nodes": nodes}


def pfpt_oms_return_chain() -> dict:
    from pfpt import payloads as PP
    from pfpt import settings as PC
    rc = {"return_order_code": "steps[0].data"}    # 批退建单返回 WR...
    nodes = [
        nd(1, "批退-基本信息保存(建单,返回WR...)", "POST", f"{W}/return-order/base-info/save",
           PP.return_base(f"SF{TS}")),
        nd(2, "批退-详情", "POST", f"{W}/return-order/detail",
           {"return_order_code": None}, {"return_order_code": "prev.data"}),
        nd(3, "批退-添加退货商品", "POST", f"{W}/return-order/detail/add",
           {"return_order_code": None, "product_code_list": [PC.TEST_PRODUCT_CODE],
            "operator_id": PC.OPERATOR_ID}, rc),
        nd(4, "批退-明细列表(取 return_detail_code)", "POST", f"{W}/return-order/detail/list",
           {"return_order_code": None, "keyword": ""}, rc),
        nd(5, "批退-修改退货数量(需手工填 return_detail_code)", "POST",
           f"{W}/return-order/detail/update-quantity",
           {"return_order_code": None, "operator_id": PC.OPERATOR_ID,
            "return_detail_code": None, "quantity": 1}, rc),
        nd(6, "批退-提交审批", "POST", f"{W}/return-order/base-info/commit",
           PP.return_commit(None, f"SF{TS}"), rc),
        nd(7, "批退-审批通过", "POST", f"{W}/return-order/change-status",
           {"return_order_code": None, "operation": "pass", "operator_id": PC.OPERATOR_ID}, rc),
        nd(8, "批退-列表查询", "POST", f"{W}/return-order/list/page", PP.return_list_page()),
    ]
    return {"chain_name": "批退-OMS(建单→提交→审批→列表)", "business_code": "pfpt-oms-return",
            "description": "批发批退-OMS域：批退建单→加商品→提交→审批。改数量需手工补 return_detail_code。",
            "nodes": nodes}


def pfpt_oms_query_chain() -> dict:
    from pfpt import payloads as PP
    from pfpt import settings as PC
    nodes = [
        nd(1, "库存查询(OMS)", "POST", "/erp-control-stock-center/report/form/query-page-list",
           PP.stock_query(PC.TEST_PRODUCT_CODE)),
        nd(2, "出库-查看快递单号(OMS)", "POST",
           "/erp-warehouse-scheduling/stock-ops-query/query-express",
           PP.query_express("WO_PLACEHOLDER")),
        nd(3, "出库-获取/放行订单号(OMS)", "POST",
           "/erp-warehouse-scheduling/stock-ops-query/express-release",
           PP.express_release("WO_PLACEHOLDER")),
        nd(4, "订单详情(OMS)", "POST", "/oms-query/order/query-order-vo",
           PP.order_vo("EO_PLACEHOLDER")),
    ]
    return {"chain_name": "批发批退-OMS查询(库存/快递/订单)", "business_code": "pfpt-oms-query",
            "description": "批发批退-OMS域只读查询：库存、查快递、放行、订单详情（可读可跑；注意替换占位单号）。",
            "nodes": nodes}


def pfpt_wms_chain() -> dict:
    from pfpt import payloads as PP
    nodes = [
        nd(1, "出库-出库单状态查询(WMS)", "POST", "/wms-query/delivery-order/page/query",
           PP.delivery_order_page()),
        nd(2, "出库-一键出库(WMS,需手填 delivery_code/business_code)", "POST",
           "/wms-stock-out/delivery-order/auto/stock-out",
           PP.auto_stock_out("WO_PLACEHOLDER", "EO_PLACEHOLDER")),
        nd(3, "销退-提交销退(WMS,需手填 express_code)", "POST",
           "/erp-wms-stock-in-service/delivery-notice/return-inspection/express",
           PP.return_inspection_express("SF_PLACEHOLDER")),
        nd(4, "入库-到货通知单列表(WMS)", "POST", "/wms-query/delivery-notice/page/query",
           PP.delivery_notice_page()),
        nd(5, "入库-按箱号入库(WMS,需手填 box_no)", "POST",
           "/erp-wms-stock-in-service/delivery-notice/return-inspection/confirm-receipt-by-box",
           PP.confirm_receipt_by_box("10100788098")),
    ]
    return {"chain_name": "出库/销退/入库-WMS(需动态单号)", "business_code": "pfpt-wms-outbound",
            "description": "批发批退-WMS域：出库→提交销退→到货通知→按箱入库；多数步骤需先知道 WO/EO/快递号，作链路档案+手工执行。",
            "nodes": nodes}


def pfpt_chains() -> list:
    return [pfpt_oms_wholesale_chain(), pfpt_oms_return_chain(),
            pfpt_oms_query_chain(), pfpt_wms_chain()]


# =========================================================================== #
# 营销（marketing）——按域：MPC / EUREKA / OMS / WMS / MKT
# =========================================================================== #
def marketing_chains() -> list:
    from marketing import payloads as MP
    ts = TS
    mpc_plan = [
        nd(1, "计划-推广渠道枚举(MPC)", "GET", "/project/channels/list"),
        nd(2, "计划-保存草稿(MPC)", "POST", "/project/draft",
           MP.project_draft_payload(project_name=f"AUTO-快照-{ts}")),
        nd(3, "计划-列表查询(MPC)", "POST", "/project/list", MP.project_list_payload()),
        nd(4, "计划-提交触审(MPC)", "POST", "/touch-audit/promotion-plan/check-repeat",
           MP.project_check_repeat_payload(project_name=f"AUTO-快照-{ts}")),
        nd(5, "计划-详情(MPC,GET,需填 project_id)", "GET",
           "/project/detail?id={project_id}&userId=7767", None, {"project_id": "steps[1].data.id"}),
        nd(6, "计划-提交审批(MPC,需 planSheets)", "POST", "/project/saveAndSubmit",
           MP.project_save_and_submit_payload(project_name=f"AUTO-快照-{ts}", plan_sheets=[])),
        nd(7, "计划-审批通过(MPC,需 id)", "POST", "/project/approval", MP.project_approval_payload(None)),
        nd(8, "计划-预算池(MPC,需 projectIds)", "POST", "/workbench/budget-pool",
           MP.budget_pool_payload([])),
    ]
    mpc_coop = [
        nd(1, "合作-达人列表(MPC)", "POST", "/kol/list", MP.kol_list_payload()),
        nd(2, "合作-意向触审(MPC)", "POST", "/touch-audit/intention/is-audit", MP.intention_audit_payload()),
        nd(3, "合作-提交意向(MPC)", "POST", "/cooperation/submit", MP.cooperation_submit_payload()),
        nd(4, "合作-列表查询(MPC)", "POST", "/cooperation/list", MP.cooperation_list_payload()),
        nd(5, "合作-意向审批(MPC,需 id)", "POST", "/cooperation/approval", MP.cooperation_approval_payload(None)),
        nd(6, "合作-确立触审(MPC,需 id/planList/fees)", "POST",
           "/touch-audit/cooperation/check-cooperation-repeat",
           MP.cooperation_check_repeat_payload(id=None, plan_list=[], fees=[])),
        nd(7, "合作-确立提交(MPC,需 id/planList/fees)", "POST", "/cooperation/establish",
           MP.cooperation_establish_payload(id=None, plan_list=[], fees=[])),
        nd(8, "合作-费用列表(MPC)", "POST", "/cooperation-fee/page-list",
           MP.cooperation_fee_page_list_payload()),
    ]
    eureka = [
        nd(1, "商品选择查询(EUREKA)", "POST", "/fims/take-inventory/query-page-list",
           MP.take_inventory_payload()),
        nd(2, "领用单查询(EUREKA)", "POST", "/fims/take/query-page-list", MP.take_page_list_payload()),
        nd(3, "费用申请单查询(EUREKA)", "POST", "/fims/expenses/query-list", MP.expenses_list_payload()),
    ]
    oms = [
        nd(1, "库存查询(OMS)", "POST", "/erp-control-stock-center/report/form/query-page-list",
           MP.stock_query_payload()),
        nd(2, "查看快递单号(OMS,需 bill_code)", "POST",
           "/erp-warehouse-scheduling/stock-ops-query/query-express",
           MP.query_express_payload(bill_code="WO_PLACEHOLDER")),
        nd(3, "获取快递单号(OMS,需 bill_code)", "POST",
           "/erp-warehouse-scheduling/stock-ops-query/express-release",
           MP.express_release_payload(bill_code="WO_PLACEHOLDER")),
        nd(4, "订单详情(OMS,需 order_code)", "POST", "/oms-query/order/query-order-vo",
           MP.order_query_vo_payload(order_code="EO_PLACEHOLDER")),
    ]
    wms = [
        nd(1, "出库单状态查询(WMS)", "POST", "/wms-query/delivery-order/page/query",
           MP.wms_delivery_page_payload()),
        nd(2, "一键出库(WMS,需 delivery_code/business_code)", "POST",
           "/wms-stock-out/delivery-order/auto/stock-out",
           MP.wms_auto_stock_out_payload(delivery_code="WO_PLACEHOLDER", business_code="EO_PLACEHOLDER")),
    ]
    mkt = [
        nd(1, "充值单查询(MKT)", "POST", "/pf-recharge-order/page-list",
           MP.recharge_order_page_list_payload()),
    ]
    return [
        {"chain_name": "营销-计划链路(MPC: 渠道→草稿→列表→触审→提交→审批→预算池)",
         "business_code": "marketing-mpc-plan",
         "description": "营销-MPC域：计划/推广链路；提交/审批/详情依赖 projectId，作档案+手工执行。",
         "nodes": mpc_plan},
        {"chain_name": "营销-合作链路(MPC: 达人→意向→提交→审批→确立)",
         "business_code": "marketing-mpc-cooperation",
         "description": "营销-MPC域：意向/合作链路；确立需 planList/fees 与 allotRatio=1，作档案+手工执行。",
         "nodes": mpc_coop},
        {"chain_name": "营销-查询(EUREKA: 商品/领用/费用)", "business_code": "marketing-eureka-query",
         "description": "营销-EUREKA域只读查询。", "nodes": eureka},
        {"chain_name": "营销-查询(OMS: 库存/快递/订单)", "business_code": "marketing-oms-query",
         "description": "营销-OMS域只读查询（注意替换占位单号）。", "nodes": oms},
        {"chain_name": "营销-出库(WMS: 出库单/一键出库)", "business_code": "marketing-wms-outbound",
         "description": "营销-WMS域出库（需动态单号）。", "nodes": wms},
        {"chain_name": "营销-充值单(MKT)", "business_code": "marketing-mkt-recharge",
         "description": "营销-marketing 域充值单查询。", "nodes": mkt},
    ]


def _dom_pfpt() -> dict:
    from pfpt import settings as PC
    return {"oms": (PC.OMS_BASE_URL, PC.oms_headers()), "wms": (PC.WMS_BASE_URL, PC.token_headers())}


def _dom_mkt() -> dict:
    from marketing import settings as MS
    return {k: (MS.HOSTS[k], MS.headers_for(k)) for k in ("mpc", "eureka", "oms", "wms", "marketing", "open")}


def cross_chains() -> list:
    """跨域链：节点各带 base_url+headers，无需环境即可一条链跑多域。"""
    from pfpt import payloads as PP
    from pfpt import settings as PC
    D = _dom_pfpt()
    om, oh = D["oms"]
    wm, wh = D["wms"]
    probe = [
        nd(1, "OMS-库存查询", "POST", "/erp-control-stock-center/report/form/query-page-list",
           PP.stock_query(PC.TEST_PRODUCT_CODE), None, om, oh),
        nd(2, "WMS-出库单查询", "POST", "/wms-query/delivery-order/page/query",
           PP.delivery_order_page(), None, wm, wh),
    ]
    from marketing import payloads as MP
    M = _dom_mkt()
    mp, mh = M["mpc"]
    eo, eh = M["eureka"]
    oo, oh2 = M["oms"]
    wo, wh2 = M["wms"]
    mo, mh2 = M["marketing"]
    mkt_probe = [
        nd(1, "MPC-渠道枚举", "GET", "/project/channels/list", None, None, mp, mh),
        nd(2, "EUREKA-商品查询", "POST", "/fims/take-inventory/query-page-list",
           MP.take_inventory_payload(), None, eo, eh),
        nd(3, "OMS-库存查询", "POST", "/erp-control-stock-center/report/form/query-page-list",
           MP.stock_query_payload(), None, oo, oh2),
        nd(4, "WMS-出库单查询", "POST", "/wms-query/delivery-order/page/query",
           MP.wms_delivery_page_payload(), None, wo, wh2),
        nd(5, "MKT-充值单查询", "POST", "/pf-recharge-order/page-list",
           MP.recharge_order_page_list_payload(), None, mo, mh2),
    ]
    return [
        {"chain_name": "【跨域探针】OMS+WMS 只读(库存/出库单)", "business_code": "probe-cross-oms-wms",
         "description": "跨域验证：第1步走 OMS、第2步走 WMS（节点自带 base_url/headers，无需环境）。",
         "nodes": probe},
        {"chain_name": "【跨域探针】营销 MPC+EUREKA+OMS+WMS+MKT", "business_code": "probe-cross-marketing",
         "description": "跨域验证：一条链跨 5 个域，节点各自带 base_url/headers。",
         "nodes": mkt_probe},
    ]


def seed_envs(client) -> int:
    envs: list = []
    try:
        from pfpt import settings as PC
        envs += [("pfpt-OMS测试", PC.OMS_BASE_URL, PC.oms_headers()),
                 ("pfpt-WMS测试", PC.WMS_BASE_URL, PC.token_headers())]
    except Exception as exc:  # noqa: BLE001
        print(f"[warn] 读取 pfpt 配置失败: {exc}")
    try:
        from marketing import settings as MS
        for key in ("mpc", "eureka", "oms", "wms", "marketing", "open"):
            envs.append((f"marketing-{key}测试", MS.HOSTS[key], MS.headers_for(key)))
    except Exception as exc:  # noqa: BLE001
        print(f"[warn] 读取 marketing 配置失败: {exc}")

    existing = {e["env_name"] for e in (client.get("/api/v1/environments").json().get("data") or [])}
    created = 0
    for name, base, headers in envs:
        if name in existing:
            continue
        res = client.post("/api/v1/environments", json={
            "env_name": name, "base_url": base, "headers": headers,
            "remark": "seed(各域环境，供快照链执行)", "create_user": "seed",
        }).json()
        if res.get("code") == 200:
            print(f"[env]  {name} -> id={res['data'].get('id')}  ({base})")
            created += 1
        else:
            print(f"[env-FAIL] {name}: {res.get('code')} {res.get('msg')}")
    return created


def main() -> int:
    client = TestClient(app)
    env_created = seed_envs(client)
    chains = pfpt_chains() + marketing_chains() + cross_chains()
    created = skipped = failed = 0
    for ch in chains:
        bc = ch["business_code"]
        existing = client.get("/api/v1/snapshots", params={"business_code": bc}).json().get("data") or []
        if existing:
            print(f"[skip] {bc} 已存在（{len(existing)} 个版本）")
            skipped += 1
            continue
        res = client.post("/api/v1/snapshots", json={
            "chain_name": ch["chain_name"], "business_code": bc,
            "description": ch["description"], "create_user": "seed", "nodes": ch["nodes"],
        }).json()
        if res.get("code") == 200:
            d = res["data"]
            print(f"[ok]   {bc} -> id={d.get('id')} {d.get('version')} 节点={len(d.get('nodes') or [])}")
            created += 1
        else:
            print(f"[FAIL] {bc}: {res.get('code')} {res.get('msg')}")
            failed += 1
    print(f"\n合计：新建={created} 跳过={skipped} 失败={failed} 环境新建={env_created}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
