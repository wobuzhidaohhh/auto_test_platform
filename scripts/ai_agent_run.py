"""联调 / 使用自研 Agent（AI探索性测试助手）。

走平台内部接口：/ai/generate（调真实 Agent）→ 预览 → 可选 /ai/generate/confirm 落库。

用法：
    python scripts/ai_agent_run.py                                  # 默认业务 demo-agent，只预览
    python scripts/ai_agent_run.py demo-agent "你的提示词"            # 指定业务编码 + 提示词
    python scripts/ai_agent_run.py demo-agent "你的提示词" --save      # 预览并落库（写入用例库）
"""
import argparse
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.core.config import settings  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402
from app.main import app  # noqa: E402

DEFAULT_BC = "demo-agent"
DEFAULT_PROMPT = """请根据以下信息生成测试用例：
接口：POST /api/order/check
入参：qty(数量)、channel(渠道)、country(国家)
出参：province、city、area、street
本次要测的字段：qty、channel、country
前置条件：通道=normal；开关=on"""


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("business_code", nargs="?", default=DEFAULT_BC)
    parser.add_argument("prompt", nargs="?", default=DEFAULT_PROMPT)
    parser.add_argument("--save", action="store_true", help="预览后确认落库")
    args = parser.parse_args()

    print(f"AI_MODE={settings.AI_MODE}  base={settings.AI_BASE_URL}  agent={settings.AI_AGENT_CODE}")
    client = TestClient(app)

    if args.save:  # 落库前先清掉同名业务的旧数据，避免重复
        with SessionLocal() as db:
            db.execute(text("DELETE FROM test_case WHERE business_code=:b"), {"b": args.business_code})
            db.execute(text("DELETE FROM business WHERE business_code=:b"), {"b": args.business_code})
            db.execute(text("DELETE FROM ai_generation_record WHERE business_code=:b"), {"b": args.business_code})
            db.commit()

    print("calling agent ...")
    resp = client.post("/api/v1/ai/generate", json={
        "business_code": args.business_code, "prompt": args.prompt,
    }).json()
    if resp.get("code") != 200:
        print(f"!! 生成失败: {resp.get('code')} {resp.get('msg')}")
        return 1

    data = resp["data"]
    record = client.get(f"/api/v1/ai/records/{data['record_id']}").json()["data"]
    if data.get("status") != "待确认":
        message = record.get("error_message") or "（Agent 未返回可用内容）"
        print(f"!! 生成未成功：status={data.get('status')}\n   {message}")
        pathlib.Path(__file__).with_name("_ai_agent_run.json").write_text(
            json.dumps({"status": data.get("status"), "error": message}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return 1
    cases = (data.get("preview") or {}).get("cases") or []
    print(f"\n[生成] record_id={data['record_id']} status={data['status']} "
          f"model={data['model_name']} 用例数={len(cases)}")
    for c in cases:
        print(f"  - [{c['case_type']:<10}] {c['case_name']}  接口={c.get('method')} {c.get('api_path')}")
        print(f"      入参字段={c.get('input_fields')} 入参值={c.get('request_body')} 出参字段={c.get('output_fields')}")

    # 写一份 UTF-8 结果文件（含链路），便于查看（避免控制台编码问题）
    chain = (data.get("preview") or {}).get("chain") or {}
    pathlib.Path(__file__).with_name("_ai_agent_run.json").write_text(
        json.dumps({
            "status": data["status"],
            "case_count": len(cases),
            "chain_name": chain.get("chain_name"),
            "chain_nodes": chain.get("nodes") or [],
            "cases": cases[:3],
        }, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"[链路] {chain.get('chain_name')}  节点数={len(chain.get('nodes') or [])}")

    if args.save:
        conf = client.post("/api/v1/ai/generate/confirm", json={
            "record_id": data["record_id"], "save_chain": True, "save_cases": True,
        }).json()["data"]
        print(f"\n[落库] status={conf['status']} 已保存用例 {len(conf['saved_case_ids'])} 条")
        print(f"[查看] 前端 → 测试用例库 → 业务「{args.business_code}」")
    else:
        print("\n（仅预览，未落库；加 --save 可写入用例库）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
