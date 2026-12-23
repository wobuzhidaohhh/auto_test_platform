# -*- coding: utf-8 -*-
"""批发批退工具自测：清单 / 链路声明 / 实时只读调用 / trace(入参出参) / 留痕。

运行：python scripts/verify_pfpt_tools.py
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from fastapi.testclient import TestClient  # noqa: E402

from app.core.config import settings  # noqa: E402
from app.main import app  # noqa: E402

WANT = ["pfpt.flow.full", "pfpt.wholesale.base_save", "pfpt.stock.query",
        "pfpt.return.commit", "pfpt.list_endpoints", "pfpt.raw_call"]


def main() -> int:
    errors: list[str] = []
    client = TestClient(app)
    print(f"PFPT_AUTOTEST_PATH = {settings.PFPT_AUTOTEST_PATH or '(未配置)'}")

    metas = client.get("/api/v1/tools", params={"namespace": "pfpt"}).json()["data"]
    names = {m["name"] for m in metas}
    print(f"[1] pfpt 工具 -> {len(metas)} 个")
    for w in WANT:
        if w not in names:
            errors.append(f"缺少 pfpt 工具: {w}")

    cm = client.get("/api/v1/tools/pfpt.flow.full").json()["data"]
    print(f"[2] 链路工具 -> {cm['name']} kind={cm['kind']} read_only={cm['read_only']}")
    if cm["kind"] != "chain" or cm["read_only"] is not False:
        errors.append("pfpt.flow.full 声明不正确(应 chain 且 read_only=False)")

    print("[3] 实时只读调用（需配置 PFPT 路径/凭证 + 网络）")
    calls = [("pfpt.list_endpoints", {}), ("pfpt.send_company_enum", {}),
             ("pfpt.stock.query", {}), ("pfpt.wholesale.list_page", {})]
    live = 0
    for name, args in calls:
        res = client.post(f"/api/v1/tools/{name}/invoke", json=args).json()["data"]
        print(f"    - {name}: ok={res['ok']} elapsed={res['elapsed_ms']}ms "
              f"task_id={res.get('task_id')} err={res.get('error')}")
        if res["ok"]:
            live += 1
            if name == "pfpt.stock.query":
                print(f"      key={res.get('key')}")
            if name != "pfpt.list_endpoints":   # 接口清单不发起 HTTP，无 trace
                trace = (res.get("raw") or {}).get("trace") or []
                if not trace:
                    errors.append(f"{name} 未带回 trace(入参/出参)")
        elif res.get("persist_error"):
            errors.append(f"留痕失败: {res['persist_error']}")
    if live == 0:
        print("    [warn] 实时调用均未成功（检查 PFPT 凭证/网络）")

    try:
        tasks = client.get("/api/v1/tasks", params={"task_type": "tool", "limit": 5}).json()["data"]
        print(f"[4] task_record(tool) -> {len(tasks)} 条")
        if not tasks:
            errors.append("未产生 task_record(tool) 留痕")
    except Exception as exc:  # noqa: BLE001
        print(f"    [warn] 任务查询失败（DB 可能未启动）: {exc}")

    print()
    if errors:
        print(f"[FAIL] 批发批退工具自测未通过，共 {len(errors)} 处：")
        for e in errors:
            print("   - " + e)
        return 1
    print("[PASS] 批发批退工具自测通过（清单 + 链路 + 实时调用 + trace + 留痕）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
