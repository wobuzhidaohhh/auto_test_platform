"""Step 7 自测：AI 生成（Mock）→ 留痕 → 人工确认落库 → 驳回/巡检分支。

运行： python scripts/verify_ai.py
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.core.config import settings  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402
from app.main import app  # noqa: E402

BUSINESS = "BC-AI-VERIFY"


def _cleanup(db):
    db.execute(text("DELETE FROM snapshot_node WHERE chain_id IN (SELECT id FROM snapshot_chain WHERE business_code=:b)"), {"b": BUSINESS})
    db.execute(text("DELETE FROM snapshot_chain WHERE business_code=:b"), {"b": BUSINESS})
    db.execute(text("DELETE FROM test_case WHERE business_code=:b"), {"b": BUSINESS})
    db.execute(text("DELETE FROM business WHERE business_code=:b"), {"b": BUSINESS})
    db.execute(text("DELETE FROM ai_generation_record WHERE business_code=:b"), {"b": BUSINESS})
    db.commit()


def main() -> int:
    settings.AI_MODE = "mock"  # 自测固定走本地 Mock，避免真实调用 Agent
    errors: list[str] = []
    client = TestClient(app)
    with SessionLocal() as db:
        _cleanup(db)

    # 1) 生成（预览，不落业务表）
    d = client.post("/api/v1/ai/generate", json={
        "business_code": BUSINESS, "prompt": "生成采购链路和用例", "project_url": "https://project/123",
    }).json()["data"]
    rec_id = d["record_id"]
    preview = d["preview"]
    print(f"[1] 生成 record_id={rec_id} status={d['status']} intent={d['intent']} "
          f"nodes={len(preview['chain']['nodes'])} cases={len(preview['cases'])} model={d['model_name']}")
    if d["status"] != "待确认" or d["intent"] != "generate":
        errors.append("生成记录状态/intent 不正确")
    if len(preview["chain"]["nodes"]) != 3 or len(preview["cases"]) != 3:
        errors.append("预览内容数量不正确")
    # 确认前不应落库
    if client.get("/api/v1/snapshots", params={"business_code": BUSINESS}).json()["data"]:
        errors.append("确认前不应写入快照表")
    if client.get("/api/v1/cases", params={"business_code": BUSINESS}).json()["data"]:
        errors.append("确认前不应写入用例表")

    # 2) 人工确认落库
    c = client.post("/api/v1/ai/generate/confirm", json={
        "record_id": rec_id, "save_chain": True, "save_cases": True, "create_user": "tester",
    }).json()["data"]
    print(f"[2] 确认落库 status={c['status']} snapshot_id={c['saved_snapshot_id']} case_ids={c['saved_case_ids']}")
    if c["status"] != "成功" or not c["saved_snapshot_id"] or len(c["saved_case_ids"]) != 3:
        errors.append("确认落库结果不正确")

    # 3) 校验写入的业务表
    chains = client.get("/api/v1/snapshots", params={"business_code": BUSINESS}).json()["data"]
    cases = client.get("/api/v1/cases", params={"business_code": BUSINESS}).json()["data"]
    print(f"[3] 快照链路 {len(chains)} 条(node_count={chains[0]['node_count'] if chains else '-'})，用例 {len(cases)} 条")
    if len(chains) != 1 or chains[0]["node_count"] != 3:
        errors.append("快照链路写入不正确")
    if len(cases) != 3:
        errors.append("用例写入不正确")

    # 3b) 校验业务 + 功能用例字段
    biz = next((x for x in client.get("/api/v1/businesses").json()["data"] if x["business_code"] == BUSINESS), None)
    funcs = [c for c in cases if c["case_type"] == "functional"]
    print(f"[3b] 业务={biz['business_name'] if biz else None} 功能用例={len(funcs)} "
          f"case_no={funcs[0]['case_no'] if funcs else None}")
    if not biz or biz["business_name"] != "采购全流程":
        errors.append("AI 确认未创建业务")
    if not funcs or funcs[0]["case_no"] != "FUNC-001" or funcs[0]["expected"] != "库存扣减，单据状态=已出库":
        errors.append("功能用例字段未正确落库")

    # 3c) 提示词决定「本次要测的字段」（不给字段 → 默认 qty；说渠道 → channel）
    ifaces = [c for c in cases if c["case_type"] == "interface"]
    if not ifaces or ifaces[0].get("input_fields") != ["qty"]:
        errors.append(f"默认被测字段不正确: {ifaces[0].get('input_fields') if ifaces else None}")
    g2 = client.post("/api/v1/ai/generate", json={
        "business_code": BUSINESS, "prompt": "我想测试渠道这个字段",
    }).json()["data"]
    iface2 = [c for c in g2["preview"]["cases"] if c["case_type"] == "interface"]
    print(f"[3c] 提示词驱动 tested_fields={g2['preview'].get('tested_fields')} "
          f"入参字段={iface2[0]['input_fields'] if iface2 else None}")
    if not iface2 or iface2[0]["input_fields"] != ["channel"]:
        errors.append("提示词未决定被测字段")

    # 4) 重复确认 -> 400
    r = client.post("/api/v1/ai/generate/confirm", json={"record_id": rec_id}).json()
    print(f"[4] 重复确认 -> code={r.get('code')}")
    if r.get("code") != 400:
        errors.append("重复确认应返回 400")

    # 5) 记录详情
    det = client.get(f"/api/v1/ai/records/{rec_id}").json()["data"]
    print(f"[5] 记录详情 status={det['status']} snapshot_id={det['snapshot_id']} case_id={det['case_id']}")
    if det["status"] != "成功" or det["snapshot_id"] != c["saved_snapshot_id"]:
        errors.append("记录详情不正确")

    # 6) 驳回分支
    r2 = client.post("/api/v1/ai/generate", json={"business_code": BUSINESS, "prompt": "再来一版"}).json()["data"]["record_id"]
    rej = client.post(f"/api/v1/ai/records/{r2}/reject").json()["data"]
    print(f"[6] 驳回 -> record_id={r2} status={rej['status']}")
    if rej["status"] != "失败":
        errors.append("驳回后状态应为失败")

    # 7) 巡检分支（占位）
    insp = client.post("/api/v1/ai/generate", json={"business_code": BUSINESS, "prompt": "巡检该业务接口变更"}).json()["data"]
    print(f"[7] 巡检分支 intent={insp['intent']} affected={insp['preview'].get('affected_api_list')}")
    if insp["intent"] != "inspect":
        errors.append("巡检指令应识别为 inspect")

    # 8) 记录列表筛选
    lst = client.get("/api/v1/ai/records", params={"business_code": BUSINESS, "status": "成功"}).json()["data"]
    print(f"[8] 记录列表(status=成功) {len(lst)} 条")
    if rec_id not in [x["id"] for x in lst]:
        errors.append("记录列表未包含已确认记录")

    # 清理
    with SessionLocal() as db:
        _cleanup(db)
        aic = db.execute(text("SELECT COUNT(*) FROM ai_generation_record")).scalar_one()
        sc = db.execute(text("SELECT COUNT(*) FROM snapshot_chain")).scalar_one()
        cc = db.execute(text("SELECT COUNT(*) FROM test_case")).scalar_one()
    print(f"[cleanup-check] ai_generation_record={aic} snapshot_chain={sc} test_case={cc}")

    print()
    if errors:
        print(f"[FAIL] AI 自测未通过，共 {len(errors)} 处问题：")
        for e in errors:
            print("   - " + e)
        return 1
    print("[PASS] AI 生成自测通过（预览不落库/确认落库/重复确认拦截/详情/驳回/巡检分支/记录筛选）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
