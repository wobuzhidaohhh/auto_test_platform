# -*- coding: utf-8 -*-
"""工具集自测：清单 / 读写·链路·产品经理工具 / 入参校验 / 实时只读调用 / MCP 服务 / 留痕。

运行：python scripts/verify_tools.py
"""
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from fastapi.testclient import TestClient  # noqa: E402

from app.core.config import settings  # noqa: E402
from app.main import app  # noqa: E402

READ_WANT = ["marketing.list_channels", "marketing.get_project_detail", "marketing.get_stock"]
WRITE_WANT = ["marketing.submit_intention", "marketing.establish_cooperation", "marketing.send_commit"]
CHAIN_WANT = ["marketing.run_full_regression", "marketing.run_send_flow"]
PMC_WANT = ["pm.ask_product_manager"]


def _mcp(client, body: dict) -> dict | None:
    """调用 MCP 端点并解析 SSE 里的 data: JSON。"""
    resp = client.post("/api/v1/mcp", json=body)
    if resp.status_code == 202:
        return None
    for line in resp.text.splitlines():
        line = line.strip()
        if line.startswith("data:"):
            return json.loads(line[5:].strip())
    return None


def main() -> int:
    errors: list[str] = []
    client = TestClient(app)
    print(f"MARKETING_AUTOTEST_PATH = {settings.MARKETING_AUTOTEST_PATH or '(未配置)'}")
    print(f"PM_MCP_URL = {settings.PM_MCP_URL or '(未配置)'}")

    metas = client.get("/api/v1/tools").json()["data"]
    names = [m["name"] for m in metas]
    ns_count: dict[str, int] = {}
    for m in metas:
        ns_count[m["namespace"]] = ns_count.get(m["namespace"], 0) + 1
        if not m.get("input_schema") or not m.get("output_schema"):
            errors.append(f"工具缺少 schema: {m['name']}")
    print(f"[1] 工具清单 -> {len(metas)} 个 {ns_count}")
    for group, want in (("只读", READ_WANT), ("写", WRITE_WANT), ("链路", CHAIN_WANT), ("产品经理", PMC_WANT)):
        missing = [w for w in want if w not in names]
        if missing:
            errors.append(f"{group}工具缺失: {missing}")

    wm = client.get("/api/v1/tools/marketing.send_commit").json()["data"]
    print(f"[2] 写工具声明 -> {wm['name']} read_only={wm['read_only']} side_effects={wm['side_effects']}")
    if wm["read_only"] is not False or not wm["side_effects"]:
        errors.append("写工具声明不正确(应 read_only=False 且有 side_effects)")

    r = client.post("/api/v1/tools/marketing.get_project_detail/invoke", json={}).json()["data"]
    print(f"[3] 缺少必填 -> ok={r['ok']} error={r['error']}")
    if r["ok"] or "缺少必填参数" not in (r.get("error") or ""):
        errors.append(f"必填校验未生效: {r}")

    print("[4] 实时只读调用（需配置路径 + 网络 + token）")
    call_args = [("marketing.list_channels", {}),
                 ("marketing.list_kols", {"page_size": 3}),
                 ("marketing.list_cooperations", {"page_size": 3}),
                 ("marketing.get_stock", {})]
    live_ok = 0
    for name, args in call_args:
        res = client.post(f"/api/v1/tools/{name}/invoke", json=args).json()["data"]
        print(f"    - {name}: ok={res['ok']} elapsed={res['elapsed_ms']}ms "
              f"task_id={res.get('task_id')} err={res.get('error')}")
        if res["ok"]:
            live_ok += 1
        elif res.get("persist_error"):
            errors.append(f"留痕失败: {res['persist_error']}")
    if live_ok == 0:
        print("    [warn] 实时调用均未成功（可能未配置路径 / 无网络 / token 失效）")

    print("[5] MCP 服务 (POST /api/v1/mcp)")
    init = _mcp(client, {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
        "protocolVersion": "2025-06-18", "capabilities": {},
        "clientInfo": {"name": "verify", "version": "1"}}})
    proto = ((init or {}).get("result") or {}).get("protocolVersion")
    print(f"    initialize -> protocolVersion={proto}")
    if not proto:
        errors.append("MCP initialize 未返回 protocolVersion")

    tlist = _mcp(client, {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}})
    mtools = ((tlist or {}).get("result") or {}).get("tools", [])
    print(f"    tools/list -> {len(mtools)} 个工具")
    if len(mtools) != len(metas):
        errors.append(f"MCP tools/list 数量与 REST 不一致: {len(mtools)} vs {len(metas)}")

    tcall = _mcp(client, {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {
        "name": "marketing.list_channels", "arguments": {}}})
    result_obj = (tcall or {}).get("result") or {}
    env = result_obj.get("structuredContent") or {}
    print(f"    tools/call list_channels -> isError={result_obj.get('isError')} "
          f"ok={env.get('ok')} task_id={env.get('task_id')}")
    if "工具不存在" in str(env.get("error")):
        errors.append("MCP tools/call 未路由到工具")

    try:
        tasks = client.get("/api/v1/tasks", params={"task_type": "tool", "limit": 5}).json()["data"]
        print(f"[6] 留痕 task_record(tool) -> {len(tasks)} 条")
        if not tasks:
            errors.append("未产生 task_record(tool) 留痕")
    except Exception as exc:  # noqa: BLE001
        print(f"    [warn] 查询任务失败（DB 可能未启动）: {exc}")

    print()
    if errors:
        print(f"[FAIL] 工具集自测未通过，共 {len(errors)} 处：")
        for e in errors:
            print("   - " + e)
        return 1
    print("[PASS] 工具集自测通过（清单 + 读写/链路/产品经理 + 校验 + 信封 + MCP + 留痕）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
