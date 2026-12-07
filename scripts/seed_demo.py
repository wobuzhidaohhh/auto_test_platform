"""生成一个演示业务（AI Mock 生成 → 人工确认落库），用于即时查看接口用例表效果。

运行：
    python scripts/seed_demo.py                      # 默认 demo-address
    python scripts/seed_demo.py 我的业务 "我想测试数量这个字段"
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.db.session import SessionLocal  # noqa: E402
from app.main import app  # noqa: E402

DEFAULT_BC = "demo-address"
DEFAULT_PROMPT = "这是地址翻译业务，我想测试渠道、国家、数量这几个字段"


def main() -> int:
    business_code = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_BC
    prompt = sys.argv[2] if len(sys.argv) > 2 else DEFAULT_PROMPT
    client = TestClient(app)

    with SessionLocal() as db:  # 清掉该业务旧数据，避免重复
        db.execute(text("DELETE FROM test_case WHERE business_code=:b"), {"b": business_code})
        db.execute(text("DELETE FROM snapshot_node WHERE chain_id IN "
                        "(SELECT id FROM snapshot_chain WHERE business_code=:b)"), {"b": business_code})
        db.execute(text("DELETE FROM snapshot_chain WHERE business_code=:b"), {"b": business_code})
        db.execute(text("DELETE FROM business WHERE business_code=:b"), {"b": business_code})
        db.execute(text("DELETE FROM ai_generation_record WHERE business_code=:b"), {"b": business_code})
        db.commit()

    gen = client.post("/api/v1/ai/generate", json={
        "business_code": business_code, "prompt": prompt, "create_user": "demo",
    }).json()["data"]
    print(f"[1] 生成 intent={gen['intent']} 被测字段={gen['preview'].get('tested_fields')}")

    conf = client.post("/api/v1/ai/generate/confirm", json={
        "record_id": gen["record_id"], "save_chain": True, "save_cases": True,
    }).json()["data"]
    print(f"[2] 确认落库 status={conf['status']} 用例数={len(conf['saved_case_ids'])}")

    cases = client.get("/api/v1/cases", params={"business_code": business_code}).json()["data"]
    ifaces = [c for c in cases if c["case_type"] == "interface"]
    funcs = [c for c in cases if c["case_type"] == "functional"]
    print(f"[3] 业务={business_code}：接口用例 {len(ifaces)} 条，功能用例 {len(funcs)} 条")
    for c in ifaces:
        print(f"    {c['case_no']:<7} {c['case_name']} | 入参字段={c['input_fields']} | "
              f"入参={c['request_body']} | 预期={c['expect_result']}")
    print(f"[4] 打开前端 → 测试用例库 → 业务「{business_code}」查看")
    return 0


if __name__ == "__main__":
    sys.exit(main())
