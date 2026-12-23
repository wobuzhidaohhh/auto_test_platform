# -*- coding: utf-8 -*-
"""Agent Loop 自测（mock 规划器，离线可跑）：循环机制 + 工具调用 + 留痕。

运行：python scripts/verify_agent_loop.py
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from fastapi.testclient import TestClient  # noqa: E402

from app.core.config import settings  # noqa: E402
from app.main import app  # noqa: E402


def main() -> int:
    errors: list[str] = []
    client = TestClient(app)

    old_mode = settings.AI_MODE
    settings.AI_MODE = "mock"                 # 强制脚本化规划器，离线可跑
    try:
        print(f"[1] AI_MODE={settings.AI_MODE}（mock 规划器：list_channels -> get_stock -> final）")
        res = client.post("/api/v1/agent/run", json={
            "goal": "帮我测一下营销链路全流程（先确认渠道与库存）",
            "allow_write": False, "max_steps": 5,
        }).json()
        if res.get("code") != 200:
            errors.append(f"接口返回非 200: {res}")
            data = {}
        else:
            data = res["data"]
        steps = data.get("steps") or []
        tool_steps = [s for s in steps if s.get("type") == "tool"]
        final_steps = [s for s in steps if s.get("type") == "final"]
        print(f"[2] 循环结果 -> status={data.get('status')} task_id={data.get('task_id')} "
              f"tool步={len(tool_steps)} final步={len(final_steps)}")
        for s in tool_steps:
            print(f"    - 步{s['step']} {s['tool']} ok={s['ok']} key={s.get('key')} "
                  f"err={s.get('error')} 推理={s.get('thought')}")
        print(f"    final: {data.get('final')}")
        if data.get("status") != "成功":
            errors.append(f"循环未成功: {data.get('status')}")
        if len(tool_steps) != 2 or not final_steps:
            errors.append(f"轨迹不正确(应 2 个工具步 + 1 个 final): {len(tool_steps)}/{len(final_steps)}")
        if not all(s.get("ok") for s in tool_steps):
            errors.append(f"存在失败的工具步: {[s.get('error') for s in tool_steps]}")
        if "Mock" not in (data.get("final") or ""):
            errors.append(f"final 内容不正确: {data.get('final')}")

        try:
            tasks = client.get("/api/v1/tasks",
                               params={"task_type": "agent", "limit": 5}).json()["data"]
            print(f"[3] 留痕 task_record(agent) -> {len(tasks)} 条")
            if not tasks:
                errors.append("未产生 task_record(agent) 留痕")
        except Exception as exc:  # noqa: BLE001
            print(f"    [warn] 查询任务失败（DB 可能未启动）: {exc}")

        # [4] PM 单一接口：run 级会话注入（不联网，monkeypatch 捕获入参）
        from app.services.tools import registry as tregistry
        from app.services.tools import knowledge_tools
        from app.services.tools.contract import ToolContext

        captured: dict = {}

        def _fake_call(url, tool, arguments, token=None, timeout=600):
            captured.clear()
            captured.update(arguments)
            return {"content": [{"type": "text", "text": "ok"}],
                    "structuredContent": {"answer": "ok"}, "isError": False}

        knowledge_tools.call_tool_once = _fake_call
        tregistry.invoke("pm.ask_product_manager", {"message": "q"},
                         ToolContext(meta={"conversation_id": "agent-run-9",
                                           "conversation_scope": "conversation"}))
        keys = {k: captured.get(k) for k in ("conversation_id", "conversation_scope")}
        print(f"[4] PM run 级会话注入 -> {keys}")
        if keys["conversation_id"] != "agent-run-9" or keys["conversation_scope"] != "conversation":
            errors.append(f"run 级会话未注入: {keys}")

        tregistry.invoke("pm.ask_product_manager", {"message": "q", "conversation_id": "user-given"},
                         ToolContext(meta={"conversation_id": "agent-run-9"}))
        print(f"[4b] 入参优先 -> conversation_id={captured.get('conversation_id')}")
        if captured.get("conversation_id") != "user-given":
            errors.append(f"入参未优先于 run 级会话: {captured}")

        # [5] 专用规划器开关（monkeypatch ask_agent，捕获 kwargs）
        from app.services import agent_loop, ai_client

        old_path = settings.AGENT_PLANNER_INVOKE_PATH
        settings.AGENT_PLANNER_INVOKE_PATH = "/api/v1/agents/planner-xyz/messages"
        settings.AI_MODE = "agent"
        seen: dict = {}

        def _fake_ask(prompt, invoke_path=None, api_key=None):
            seen["invoke_path"] = invoke_path
            return '{"thought":"t","final":"f"}'

        ai_client.ask_agent = _fake_ask
        agent_loop.plan_next("goal", [{"name": "x", "description": "", "read_only": True,
                                       "input_schema": {}}], [])
        print(f"[5] 专用规划器 -> invoke_path={seen.get('invoke_path')}")
        if seen.get("invoke_path") != "/api/v1/agents/planner-xyz/messages":
            errors.append(f"专用规划器路径未生效: {seen}")
        settings.AGENT_PLANNER_INVOKE_PATH = old_path

    finally:
        settings.AI_MODE = old_mode
        print(f"[cleanup] AI_MODE 已还原={settings.AI_MODE}")

    print()
    if errors:
        print(f"[FAIL] Agent Loop 自测未通过，共 {len(errors)} 处：")
        for e in errors:
            print("   - " + e)
        return 1
    print("[PASS] Agent Loop 自测通过（规划→调工具→看结果→决策→留痕）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
