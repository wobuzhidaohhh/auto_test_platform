"""Step 10 自测：前端模块可导入 + ApiClient 注入 TestClient 跑通 UI 数据流。

运行： python scripts/verify_frontend.py
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

import frontend.app  # noqa: F401,E402
import frontend.views_ai  # noqa: F401,E402
import frontend.views_case  # noqa: F401,E402
import frontend.views_env  # noqa: F401,E402
import frontend.views_feishu  # noqa: F401,E402
import frontend.views_script  # noqa: F401,E402
import frontend.views_snapshot  # noqa: F401,E402
from app.core.config import settings  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402
from app.main import app as fastapi_app  # noqa: E402
from frontend.api_client import ApiClient  # noqa: E402

BUSINESS = "BC-FE-VERIFY"
DOC_URL = "https://feishu.example.com/doc/fe"
ENV_NAME = "自测环境-fe"
SCRIPT_NAME = "FE-VERIFY 脚本"


def _cleanup(db) -> None:
    db.execute(text("DELETE FROM feishu_doc_check_record WHERE business_code=:b"), {"b": BUSINESS})
    db.execute(text("DELETE FROM ai_generation_record WHERE business_code=:b"), {"b": BUSINESS})
    db.execute(text("DELETE FROM snapshot_node WHERE chain_id IN (SELECT id FROM snapshot_chain WHERE business_code=:b)"), {"b": BUSINESS})
    db.execute(text("DELETE FROM snapshot_chain WHERE business_code=:b"), {"b": BUSINESS})
    db.execute(text("DELETE FROM test_case WHERE business_code=:b"), {"b": BUSINESS})
    db.execute(text("DELETE FROM business WHERE business_code=:b"), {"b": BUSINESS})
    db.execute(text("DELETE FROM environment WHERE env_name=:n"), {"n": ENV_NAME})
    db.execute(text("DELETE FROM script_info WHERE script_name=:n"), {"n": SCRIPT_NAME})
    db.commit()


def main() -> int:
    settings.AI_MODE = "mock"  # 自测固定走本地 Mock，避免真实调用 Agent
    errors: list[str] = []
    print("[0] 前端模块导入成功（app/common/views_*）")

    client = ApiClient(session=TestClient(fastapi_app))
    with SessionLocal() as db:
        _cleanup(db)

    # 1) 健康检查
    if client.health().get("code") != 200:
        errors.append("health 失败")
    print("[1] health ->", client.health())

    # 2) 环境 CRUD
    env_id = client.post("/environments", json={
        "env_name": ENV_NAME, "base_url": "http://127.0.0.1:1", "headers": {"X": "1"},
    })["data"]["id"]
    lst = client.get("/environments", params={"env_name": ENV_NAME})["data"]
    detail = client.get(f"/environments/{env_id}")["data"]
    print(f"[2] 环境 id={env_id} 列表={len(lst)} 详情headers={detail['headers']}")
    if detail["headers"] != {"X": "1"}:
        errors.append("环境详情 headers 不正确")

    # 3) AI 生成 + 确认落库
    rec_id = client.post("/ai/generate", json={
        "business_code": BUSINESS, "prompt": "生成采购链路和用例",
    })["data"]["record_id"]
    conf = client.post("/ai/generate/confirm", json={
        "record_id": rec_id, "save_chain": True, "save_cases": True,
    })["data"]
    print(f"[3] AI确认 status={conf['status']} 快照={conf['saved_snapshot_id']} 用例={len(conf['saved_case_ids'])}")
    if conf["status"] != "成功":
        errors.append("AI 确认失败")

    snaps = client.get("/snapshots", params={"business_code": BUSINESS})["data"]
    cases = client.get("/cases", params={"business_code": BUSINESS})["data"]
    print(f"[4] 查询 快照={len(snaps)} 用例={len(cases)}")
    if not snaps or not cases:
        errors.append("AI 落库后查询为空")

    # 5) 执行快照
    ex = client.post(f"/snapshots/{snaps[0]['id']}/execute", json={"env_id": env_id})["data"]
    print(f"[5] 执行快照 status={ex['status']} executed={ex['executed_steps']}")
    if not ex.get("task_id"):
        errors.append("执行快照未返回 task_id")

    # 6) 任务列表 + 详情
    tasks = client.get("/tasks", params={"task_type": "snapshot"})["data"]
    if tasks and not client.get(f"/tasks/{tasks[0]['id']}")["data"].get("run_log"):
        errors.append("任务详情缺 run_log")
    print(f"[6] 任务 {len(tasks)} 条")

    # 7) 脚本 新增 + 执行
    sid = client.post("/scripts", json={
        "script_name": SCRIPT_NAME, "script_type": "interface",
        "script_content": "def test_a():\n    assert True\n",
    })["data"]["id"]
    exe = client.post(f"/scripts/{sid}/execute", json={})["data"]
    print(f"[7] 脚本执行 status={exe['status']} type={exe['task_type']}")
    if exe["status"] != "成功":
        errors.append("脚本执行失败")

    # 8) 巡检 + 忽略
    fs = client.post("/feishu/check", json={"business_code": BUSINESS, "doc_url": DOC_URL})["data"]
    ig = client.post(f"/feishu/records/{fs['id']}/ignore")["data"]
    print(f"[8] 巡检 {fs['check_status']} -> 忽略后 {ig['check_status']}")
    if ig["check_status"] != "忽略":
        errors.append("巡检忽略失败")

    # 清理
    client.delete(f"/environments/{env_id}")
    client.delete(f"/scripts/{sid}")
    with SessionLocal() as db:
        _cleanup(db)
        left = {
            t: db.execute(text(f"SELECT COUNT(*) FROM {t} WHERE business_code = :b"), {"b": BUSINESS}).scalar_one()
            for t in ("snapshot_chain", "test_case", "ai_generation_record", "feishu_doc_check_record")
        }
    print("[cleanup-check]", left)
    if any(left.values()):
        errors.append(f"清理不彻底: {left}")

    print()
    if errors:
        print(f"[FAIL] 前端自测未通过，共 {len(errors)} 处问题：")
        for e in errors:
            print("   - " + e)
        return 1
    print("[PASS] 前端自测通过（模块可导入 / ApiClient 打通 环境·AI·快照·用例·任务·脚本·巡检 数据流）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
