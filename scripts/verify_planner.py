# -*- coding: utf-8 -*-
"""验证「专用规划器」：给它一个规划器提示词，看它是否返回可解析的决策 JSON。

- 未配置 AGENT_PLANNER_* 时，用 AI_* 那个 Agent 试（回退路径）；
- 配置了就测专用规划器。

运行：python scripts/verify_planner.py
"""
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from app.core.config import settings  # noqa: E402
from app.services import ai_client  # noqa: E402
from app.services.agent_loop import PLANNER_PROMPT  # noqa: E402

TOOLS = [
    {"name": "pfpt.stock.query", "description": "查商品库存三项(finance/available/occupy)",
     "read_only": True, "input_schema": {"type": "object", "properties": {"product_code": {"type": "string"}}}},
    {"name": "pfpt.wholesale.base_save", "description": "批发-基本信息保存(建单)",
     "read_only": False, "input_schema": {"type": "object", "properties": {"send": {"type": "string", "enum": ["self", "sto"]}}}},
    {"name": "pfpt.list_endpoints", "description": "列出批发批退全部接口登记", "read_only": True,
     "input_schema": {"type": "object", "properties": {}}},
]


def main() -> int:
    using_planner = bool(settings.AGENT_PLANNER_INVOKE_PATH)
    print(f"规划器来源: {'AGENT_PLANNER_*（专用）' if using_planner else 'AI_*（回退）'}"
          f"  path={settings.AGENT_PLANNER_INVOKE_PATH or settings.AI_INVOKE_PATH}")
    goal = "帮我测试一下批发单提交后是否扣库存，就批发一个就行"
    prompt = PLANNER_PROMPT.format(goal=goal, tools=json.dumps(TOOLS, ensure_ascii=False),
                                   history="（暂无）")
    ans = ai_client.ask_agent(
        prompt,
        invoke_path=(settings.AGENT_PLANNER_INVOKE_PATH or None),
        api_key=(settings.AGENT_PLANNER_API_KEY or None),
    )
    print("--- 原始输出 ---")
    print(ans[:1000])
    print("--- 解析 ---")
    text = (ans or "").strip()
    if not text.startswith("{"):
        print("结果: 非 JSON（会被当作结束报告）")
        return 0
    try:
        decision = ai_client._extract_json(text)
    except Exception as exc:  # noqa: BLE001
        print("结果: JSON 解析失败 ->", exc)
        return 1
    ok = isinstance(decision, dict) and (decision.get("tool") or decision.get("final"))
    print("decision =", decision)
    print("结果:", "有效决策 ✔" if ok else "不是工具/结束决策")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
