"""Step 9 自测：回归脚本模块（真实子进程执行）。

覆盖：接口脚本(pytest)登记/执行、失败判定、UI 脚本(python)执行、环境变量注入、
      缺 Playwright 的友好提示、列表脱敏、更新/删除、落 task_record。

运行： python scripts/verify_script.py
"""
import importlib.util
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import delete, text  # noqa: E402

from app.db.models.task import TaskRecord  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402
from app.main import app  # noqa: E402

PREFIX = "自测脚本-"
IF_SCRIPT = "def test_create():\n    assert True\n\ndef test_audit():\n    assert True\n"
IF_FAIL = "def test_create():\n    assert False  # 预期失败\n"
UI_SCRIPT = "print('UI 冒烟脚本真实执行完成')\n"
ENV_SCRIPT = (
    "import os\n\n"
    "def test_env_injected():\n"
    "    assert os.environ.get('TEST_BASE_URL'), '缺少 TEST_BASE_URL'\n"
    "    assert os.environ.get('TEST_ENV_ID'), '缺少 TEST_ENV_ID'\n"
)
PW_SCRIPT = "from playwright.sync_api import sync_playwright\n\n\ndef test_ui():\n    assert True\n"


def _cleanup(db, task_ids, env_name):
    db.execute(text("DELETE FROM script_info WHERE script_name LIKE :p"), {"p": PREFIX + "%"})
    db.execute(text("DELETE FROM environment WHERE env_name=:n"), {"n": env_name})
    if task_ids:
        db.execute(delete(TaskRecord).where(TaskRecord.id.in_(task_ids)))
    db.commit()


def main() -> int:
    errors: list[str] = []
    client = TestClient(app)
    env_name = PREFIX + "环境"
    task_ids: list[int] = []
    with SessionLocal() as db:
        _cleanup(db, task_ids, env_name)

    # 0) 建执行环境（用于验证环境变量注入）
    env = client.post("/api/v1/environments", json={
        "env_name": env_name, "base_url": "http://127.0.0.1:8899", "headers": {"X-From": "verify"},
    }).json()["data"]
    print(f"[0] 环境 id={env['id']} base_url={env['base_url']}")

    # 1) 新增接口脚本（pytest 风格）
    if_script = client.post("/api/v1/scripts", json={
        "script_name": PREFIX + "接口回归", "script_type": "interface",
        "script_content": IF_SCRIPT, "remark": "pytest 风格",
    }).json()["data"]
    print(f"[1] 新增接口脚本 id={if_script['id']} 含内容={'script_content' in if_script}")

    # 2) 列表脱敏
    lst = client.get("/api/v1/scripts", params={"script_type": "interface"}).json()["data"]
    print(f"[2] 列表 {len(lst)} 条 含内容={'script_content' in (lst[0] if lst else {})}")
    if lst and "script_content" in lst[0]:
        errors.append("列表不应包含 script_content")

    # 3) 真实执行接口脚本 -> 2 passed
    d = client.post(f"/api/v1/scripts/{if_script['id']}/execute", json={}).json()["data"]
    task_ids.append(d["task_id"])
    rep = d["report"]
    print(f"[3] 接口脚本 status={d['status']} runner={rep.get('runner')} mock={rep.get('mock')} "
          f"total={rep.get('total')} passed={rep.get('passed')} failed={rep.get('failed')}")
    if d["status"] != "成功" or rep.get("runner") != "pytest" or rep.get("mock") is not False:
        errors.append("接口脚本应真实执行(pytest)")
    if rep.get("total") != 2 or rep.get("passed") != 2 or rep.get("failed") != 0:
        errors.append(f"接口脚本结果不正确: {rep}")

    # 3b) 环境变量注入：脚本断言能读到 TEST_BASE_URL / TEST_ENV_ID
    env_script = client.post("/api/v1/scripts", json={
        "script_name": PREFIX + "环境注入", "script_type": "interface", "script_content": ENV_SCRIPT,
    }).json()["data"]
    d = client.post(f"/api/v1/scripts/{env_script['id']}/execute", json={"env_id": env["id"]}).json()["data"]
    task_ids.append(d["task_id"])
    print(f"[3b] 环境注入 status={d['status']} passed={d['report'].get('passed')}")
    if d["status"] != "成功" or d["report"].get("passed") != 1:
        errors.append("环境变量未注入（TEST_BASE_URL/TEST_ENV_ID）")
    d2 = client.post(f"/api/v1/scripts/{env_script['id']}/execute", json={}).json()["data"]
    task_ids.append(d2["task_id"])
    print(f"[3c] 无环境时应失败 status={d2['status']} failed={d2['report'].get('failed')}")
    if d2["status"] != "失败" or d2["report"].get("failed") != 1:
        errors.append("未传 env_id 时不应注入环境变量")

    # 4) UI 脚本（普通 python 脚本直接跑）
    ui_script = client.post("/api/v1/scripts", json={
        "script_name": PREFIX + "UI回归", "script_type": "ui", "script_content": UI_SCRIPT,
    }).json()["data"]
    d = client.post(f"/api/v1/scripts/{ui_script['id']}/execute", json={}).json()["data"]
    task_ids.append(d["task_id"])
    print(f"[4] UI脚本 status={d['status']} task_type={d['task_type']} runner={d['report'].get('runner')} "
          f"returncode={d['report'].get('returncode')}")
    if d["status"] != "成功" or d["task_type"] != "script_ui" or d["report"].get("runner") != "python":
        errors.append("UI 脚本执行结果不正确")

    # 4b) 未安装 Playwright 时应给出友好提示
    if importlib.util.find_spec("playwright") is None:
        pw = client.post("/api/v1/scripts", json={
            "script_name": PREFIX + "UI缺依赖", "script_type": "ui", "script_content": PW_SCRIPT,
        }).json()["data"]
        d = client.post(f"/api/v1/scripts/{pw['id']}/execute", json={}).json()["data"]
        task_ids.append(d["task_id"])
        print(f"[4b] 缺playwright status={d['status']} hint={d['report'].get('hint')}")
        if d["status"] != "失败" or "playwright" not in str(d["report"].get("hint", "")).lower():
            errors.append("缺少 Playwright 时应给出安装提示")
    else:
        print("[4b] 已安装 playwright，跳过缺依赖提示校验")

    # 5) 失败脚本 -> failed=1 且有失败详情
    fail_script = client.post("/api/v1/scripts", json={
        "script_name": PREFIX + "失败脚本", "script_type": "interface", "script_content": IF_FAIL,
    }).json()["data"]
    d = client.post(f"/api/v1/scripts/{fail_script['id']}/execute", json={}).json()["data"]
    task_ids.append(d["task_id"])
    print(f"[5] 失败脚本 status={d['status']} failed={d['report'].get('failed')} "
          f"failures={len(d['report'].get('failures') or [])}")
    if d["status"] != "失败" or d["report"].get("failed") != 1 or not d["report"].get("failures"):
        errors.append("失败脚本应判定失败并记录失败详情")

    # 6) 更新脚本
    upd = client.put(f"/api/v1/scripts/{if_script['id']}",
                     json={"remark": "已更新", "cron_expr": "0 6 * * *"}).json()["data"]
    print(f"[6] 更新 -> remark={upd['remark']} cron={upd['cron_expr']}")
    if upd["remark"] != "已更新":
        errors.append("更新脚本失败")

    # 7) 删除脚本
    for sid in [if_script["id"], env_script["id"], ui_script["id"], fail_script["id"]]:
        if client.delete(f"/api/v1/scripts/{sid}").json().get("code") != 200:
            errors.append(f"删除脚本失败: {sid}")
    if client.get(f"/api/v1/scripts/{if_script['id']}").status_code != 404:
        errors.append("删除后仍可查")
    print("[7] 删除脚本 -> OK")

    with SessionLocal() as db:
        _cleanup(db, task_ids, env_name)
        sc = db.execute(text("SELECT COUNT(*) FROM script_info")).scalar_one()
        tc = db.execute(text("SELECT COUNT(*) FROM task_record")).scalar_one()
        ec = db.execute(text("SELECT COUNT(*) FROM environment")).scalar_one()
    print(f"[cleanup-check] script_info={sc} task_record={tc} environment={ec}")

    print()
    if errors:
        print(f"[FAIL] 脚本模块自测未通过，共 {len(errors)} 处问题：")
        for e in errors:
            print("   - " + e)
        return 1
    print("[PASS] 回归脚本自测通过（pytest真实执行/失败判定/UI脚本/环境变量注入/缺依赖提示/列表脱敏/更新删除）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
