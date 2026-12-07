"""Step 12 自测：项目级脚本执行（path 本地目录 / git 仓库 + 入口命令）。

用一个临时小项目验证：成功/失败判定、环境变量注入（env_vars + TEST_BASE_URL）、
产物收集(report_glob)、目录不存在、缺入口命令、git 未安装提示。

运行： python scripts/verify_script_project.py
"""
import pathlib
import shutil
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import delete, text  # noqa: E402

from app.db.models.task import TaskRecord  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402
from app.main import app  # noqa: E402

PREFIX = "自测项目-"
RUN_OK = (
    "import os, pathlib, sys\n"
    "print('BASE =', os.environ.get('TEST_BASE_URL'))\n"
    "print('EXTRA =', os.environ.get('MY_EXTRA_VAR'))\n"
    "out = pathlib.Path('out'); out.mkdir(exist_ok=True)\n"
    "out.joinpath('report.json').write_text('{\"ok\": true}', encoding='utf-8')\n"
    "print('3 passed, 0 failed')\n"
    "sys.exit(0)\n"
)
RUN_COUNT_FAIL = "print('1 passed, 2 failed')\n"
RUN_EXIT1 = "import sys\nsys.exit(1)\n"


def _cleanup(db, task_ids):
    db.execute(text("DELETE FROM script_info WHERE script_name LIKE :p"), {"p": PREFIX + "%"})
    if task_ids:
        db.execute(delete(TaskRecord).where(TaskRecord.id.in_(task_ids)))
    db.commit()


def main() -> int:
    errors: list[str] = []
    client = TestClient(app)
    task_ids: list[int] = []
    with SessionLocal() as db:
        _cleanup(db, task_ids)

    proj = pathlib.Path(tempfile.mkdtemp(prefix="verify_proj_"))
    (proj / "run_ok.py").write_text(RUN_OK, encoding="utf-8")
    (proj / "run_count_fail.py").write_text(RUN_COUNT_FAIL, encoding="utf-8")
    (proj / "run_exit1.py").write_text(RUN_EXIT1, encoding="utf-8")
    print(f"[0] 临时项目目录 = {proj}")

    def make_script(name, source, work_dir=None, run_command=None, env_vars=None, report_glob=None):
        payload = {"script_name": PREFIX + name, "script_type": "interface", "script_source": source}
        if work_dir:
            payload["work_dir"] = work_dir
        if run_command:
            payload["run_command"] = run_command
        if env_vars:
            payload["env_vars"] = env_vars
        if report_glob:
            payload["report_glob"] = report_glob
        return client.post("/api/v1/scripts", json=payload).json()["data"]

    # 1) path 模式：成功 + 环境变量注入 + 产物收集
    s1 = make_script("路径成功", "path", work_dir=str(proj), run_command="python run_ok.py",
                     env_vars={"MY_EXTRA_VAR": "hello"}, report_glob="out/*.json")
    d = client.post(f"/api/v1/scripts/{s1['id']}/execute",
                    json={"base_url": "http://example.local"}, timeout=120).json()["data"]
    task_ids.append(d["task_id"])
    rep, log = d["report"], d["run_log"]
    print(f"[1] status={d['status']} runner={rep.get('runner')} source={rep.get('source')} "
          f"parsed={rep.get('passed')}/{rep.get('total')} artifacts={rep.get('artifacts')}")
    if d["status"] != "成功" or rep.get("runner") != "command" or rep.get("mock") is not False:
        errors.append("path 项目应真实执行(command)")
    if rep.get("passed") != 3 or rep.get("total") != 3:
        errors.append(f"输出解析不正确: {rep}")
    if "EXTRA = hello" not in log or "BASE = http://example.local" not in log:
        errors.append("环境变量未注入（env_vars / TEST_BASE_URL）")
    if not rep.get("artifacts"):
        errors.append("未收集到报告产物(out/*.json)")

    # 2) 输出显示失败 -> 判失败
    s2 = make_script("输出失败", "path", work_dir=str(proj), run_command="python run_count_fail.py")
    d = client.post(f"/api/v1/scripts/{s2['id']}/execute", json={}, timeout=120).json()["data"]
    task_ids.append(d["task_id"])
    print(f"[2] status={d['status']} failed={d['report'].get('failed')}")
    if d["status"] != "失败" or d["report"].get("failed") != 2:
        errors.append("输出含失败时应判定失败")

    # 3) 退出码非 0 -> 判失败
    s3 = make_script("退出码1", "path", work_dir=str(proj), run_command="python run_exit1.py")
    d = client.post(f"/api/v1/scripts/{s3['id']}/execute", json={}, timeout=120).json()["data"]
    task_ids.append(d["task_id"])
    print(f"[3] status={d['status']} returncode={d['report'].get('returncode')}")
    if d["status"] != "失败" or d["report"].get("returncode") != 1:
        errors.append("退出码非 0 应判定失败")

    # 4) 项目目录不存在 -> 失败 + 提示
    s4 = make_script("目录不存在", "path", work_dir=str(proj / "not_exist"), run_command="python x.py")
    d = client.post(f"/api/v1/scripts/{s4['id']}/execute", json={}, timeout=60).json()["data"]
    task_ids.append(d["task_id"])
    print(f"[4] status={d['status']} hint={d['report'].get('hint')}")
    if d["status"] != "失败" or "项目目录" not in str(d["report"].get("hint", "")):
        errors.append("目录不存在时应失败并提示")

    # 5) 项目级缺「入口命令」 -> 400
    s5 = make_script("缺命令", "path", work_dir=str(proj))
    r = client.post(f"/api/v1/scripts/{s5['id']}/execute", json={}).json()
    print(f"[5] 缺入口命令 -> code={r.get('code')} msg={r.get('msg')}")
    if r.get("code") != 400:
        errors.append("缺入口命令应返回 400")

    # 6) git 模式：未安装 git 时应给出安装提示
    if shutil.which("git") is None:
        s6 = make_script("git模式", "git", work_dir="https://example.com/x.git",
                         run_command="python -m pytest -q")
        d = client.post(f"/api/v1/scripts/{s6['id']}/execute", json={}, timeout=60).json()["data"]
        task_ids.append(d["task_id"])
        print(f"[6] 缺git status={d['status']} hint={d['report'].get('hint')}")
        if d["status"] != "失败" or "git" not in str(d["report"].get("hint", "")).lower():
            errors.append("未安装 git 时应给出安装提示")
    else:
        print("[6] 已安装 git，跳过缺 git 提示校验")

    # 清理
    with SessionLocal() as db:
        _cleanup(db, task_ids)
        sid = db.execute(text("SELECT COUNT(*) FROM script_info")).scalar_one()
        tc = db.execute(text("SELECT COUNT(*) FROM task_record")).scalar_one()
    shutil.rmtree(proj, ignore_errors=True)
    print(f"[cleanup-check] script_info={sid} task_record={tc}")

    print()
    if errors:
        print(f"[FAIL] 项目级脚本自测未通过，共 {len(errors)} 处问题：")
        for e in errors:
            print("   - " + e)
        return 1
    print("[PASS] 项目级脚本自测通过（path 真实执行/环境变量注入/产物收集/失败判定/目录校验/git 提示）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
