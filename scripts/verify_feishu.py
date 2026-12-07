"""Step 8 自测：飞书文档巡检（对比→识别变更→匹配受影响项→更新方案→忽略）。

运行： python scripts/verify_feishu.py
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.db.session import SessionLocal  # noqa: E402
from app.main import app  # noqa: E402

BUSINESS = "BC-FEISHU-VERIFY"
DOC_URL = "https://feishu.example.com/doc/abc"
AUDIT_PATH = "/api/purchase/{order_id}/audit"
OLD_DOC = 'POST /api/purchase/create {"qty": 10}\nPOST /api/purchase/{order_id}/audit {"order_id": ""}'
NEW_DOC = (
    'POST /api/purchase/create {"qty": 10}\n'
    'POST /api/purchase/{order_id}/audit {"order_id": "", "remark": "x"}\n'
    "GET /api/stock/list"
)


def _cleanup(db):
    db.execute(text("DELETE FROM feishu_doc_check_record WHERE business_code=:b"), {"b": BUSINESS})
    db.execute(text("DELETE FROM snapshot_node WHERE chain_id IN (SELECT id FROM snapshot_chain WHERE business_code=:b)"), {"b": BUSINESS})
    db.execute(text("DELETE FROM snapshot_chain WHERE business_code=:b"), {"b": BUSINESS})
    db.execute(text("DELETE FROM test_case WHERE business_code=:b"), {"b": BUSINESS})
    db.commit()


def main() -> int:
    errors: list[str] = []
    client = TestClient(app)
    with SessionLocal() as db:
        _cleanup(db)

    # 准备：链路(create+audit) 与 用例(audit)
    chain = client.post("/api/v1/snapshots", json={
        "chain_name": "采购链路", "business_code": BUSINESS, "nodes": [
            {"api_path": "/api/purchase/create", "method": "POST"},
            {"api_path": AUDIT_PATH, "method": "POST"},
        ],
    }).json()["data"]
    case = client.post("/api/v1/cases", json={
        "case_name": "审核用例", "case_type": "interface", "business_code": BUSINESS,
        "api_path": AUDIT_PATH, "method": "POST",
    }).json()["data"]
    print(f"[0] 准备 chain={chain['id']}(v={chain['version']}) case={case['id']}")

    # 1) 首次巡检（无旧档，全部视为新增）
    r1 = client.post("/api/v1/feishu/check", json={
        "business_code": BUSINESS, "doc_url": DOC_URL, "mock_new_content": OLD_DOC, "create_user": "tester",
    }).json()["data"]
    print(f"[1] 首次巡检 id={r1['id']} status={r1['check_status']} change={len(r1['change_detail'])} affected={r1['affected_api_list']}")
    if r1["check_status"] != "待处理" or chain["id"] not in r1["affected_snapshot_ids"] or case["id"] not in r1["affected_case_ids"]:
        errors.append("首次巡检匹配不正确")

    # 2) 再次巡检（文档变化：audit 变更 + 新增接口）
    r2 = client.post("/api/v1/feishu/check", json={
        "business_code": BUSINESS, "doc_url": DOC_URL, "mock_new_content": NEW_DOC,
    }).json()["data"]
    types = [c["type"] for c in r2["change_detail"]]
    print(f"[2] 再次巡检 id={r2['id']} change_types={types} affected={r2['affected_api_list']}")
    print(f"    affected_snapshot_ids={r2['affected_snapshot_ids']} affected_case_ids={r2['affected_case_ids']}")
    if "接口变更(入参/出参变化)" not in types or "新增接口" not in types:
        errors.append("变更识别类型不正确")
    if chain["id"] not in r2["affected_snapshot_ids"] or case["id"] not in r2["affected_case_ids"]:
        errors.append("受影响项匹配不正确")

    # 3) 仅更新受影响项（partial）→ 快照升版本
    c = client.post(f"/api/v1/feishu/records/{r2['id']}/confirm", json={"mode": "partial"}).json()["data"]
    new_chain_id = (c.get("chain_new_ids") or [None])[0]
    print(f"[3] partial 更新 -> check_status={c['check_status']} chain_new_ids={c['chain_new_ids']} case_updated={c['case_updated_ids']}")
    if c["check_status"] != "已确认更新" or not new_chain_id or new_chain_id == chain["id"]:
        errors.append("partial 更新未生成新版本快照")
    if case["id"] not in c["case_updated_ids"]:
        errors.append("partial 未更新受影响用例")

    # 校验：新版本里受影响节点被 AI 重生成，未受影响节点保留
    nv = client.get(f"/api/v1/snapshots/{new_chain_id}").json()["data"]
    audit_node = next(n for n in nv["nodes"] if n["api_path"] == AUDIT_PATH)
    create_node = next(n for n in nv["nodes"] if n["api_path"] == "/api/purchase/create")
    print(f"[3b] 新版本 v={nv['version']} audit.desc={audit_node['description']} create.desc={create_node['description']}")
    if "AI更新" not in (audit_node["description"] or "") or not (audit_node["request_body"] or {}).get("_ai_regenerated"):
        errors.append("受影响节点未被重新生成")
    if create_node["description"] is not None:
        errors.append("未受影响节点不应被改动")

    # 4) 重复确认 -> 400
    dup = client.post(f"/api/v1/feishu/records/{r2['id']}/confirm", json={"mode": "partial"}).json()
    print(f"[4] 重复确认 -> code={dup.get('code')}")
    if dup.get("code") != 400:
        errors.append("重复确认应返回 400")

    # 5) 忽略
    r3 = client.post("/api/v1/feishu/check", json={
        "business_code": BUSINESS, "doc_url": DOC_URL, "mock_new_content": NEW_DOC,
    }).json()["data"]
    ig = client.post(f"/api/v1/feishu/records/{r3['id']}/ignore").json()["data"]
    print(f"[5] 忽略 -> check_status={ig['check_status']}")
    if ig["check_status"] != "忽略":
        errors.append("忽略后状态应=忽略")

    # 6) 记录列表
    lst = client.get("/api/v1/feishu/records", params={"business_code": BUSINESS}).json()["data"]
    print(f"[6] 记录列表 {len(lst)} 条")
    if len(lst) < 3:
        errors.append("巡检记录列表数量不正确")

    # 清理
    with SessionLocal() as db:
        _cleanup(db)
        fc = db.execute(text("SELECT COUNT(*) FROM feishu_doc_check_record")).scalar_one()
        sc = db.execute(text("SELECT COUNT(*) FROM snapshot_chain")).scalar_one()
        cc = db.execute(text("SELECT COUNT(*) FROM test_case")).scalar_one()
    print(f"[cleanup-check] feishu_doc_check_record={fc} snapshot_chain={sc} test_case={cc}")

    print()
    if errors:
        print(f"[FAIL] 飞书巡检自测未通过，共 {len(errors)} 处问题：")
        for e in errors:
            print("   - " + e)
        return 1
    print("[PASS] 飞书巡检自测通过（首次/变更识别/受影响匹配/partial升版本/重复拦截/忽略/列表）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
