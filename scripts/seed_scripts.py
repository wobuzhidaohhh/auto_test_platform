# -*- coding: utf-8 -*-
"""把本地脚本项目录入「回归脚本管理」(script_info)。

说明：平台**不会自动扫描磁盘**；脚本需按「来源=path + 项目目录 + 入口命令」登记才会出现在页面。
本脚本幂等（同名脚本已存在则跳过）。运行：python scripts/seed_scripts.py
"""
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient  # noqa: E402

from app.core.config import settings  # noqa: E402
from app.main import app  # noqa: E402


def _scripts() -> list:
    out: list = []
    if settings.PFPT_AUTOTEST_PATH:
        proj = str(settings.PFPT_AUTOTEST_PATH)   # 含 pfpt/ 包的目录即项目根（pifapitui）
        out.append({
            "script_name": "批发批退-回归(pfpt)",
            "script_type": "interface", "script_source": "path", "script_content": "",
            "work_dir": proj, "run_command": "python -m pfpt.case_runner",
            "setup_command": "python -m pip install -r requirements.txt",
            "report_glob": "case/reports/*.html",
            "remark": "批发批退端到端回归：跑 pytest 全量 → 回填 Excel + 生成 HTML 报告（case/reports/*.html）。",
        })
    if settings.MARKETING_AUTOTEST_PATH:
        proj = str(pathlib.Path(settings.MARKETING_AUTOTEST_PATH).parent)  # ...\Marketing_Full_Regression_Test
        out.append({
            "script_name": "营销全量回归(marketing)",
            "script_type": "interface", "script_source": "path", "script_content": "",
            "work_dir": proj, "run_command": "cd auto_test && python -m marketing.case_runner",
            "setup_command": "cd auto_test && python -m pip install -r requirements.txt",
            "report_glob": "../case/reports/*.html",
            "remark": "营销全量回归：跑 pytest 全量 → 生成 HTML 报告（case/reports/*.html）。",
        })
    return out


def main() -> int:
    client = TestClient(app)
    scripts = _scripts()
    if not scripts:
        print("[warn] 未配置 PFPT_AUTOTEST_PATH / MARKETING_AUTOTEST_PATH，无脚本可录入")
        return 1
    existing = {s["script_name"] for s in (client.get("/api/v1/scripts").json().get("data") or [])}
    created = 0
    for s in scripts:
        if s["script_name"] in existing:
            print(f"[skip] {s['script_name']} 已存在")
            continue
        res = client.post("/api/v1/scripts", json=s).json()
        if res.get("code") == 200:
            print(f"[ok]   {s['script_name']} -> id={res['data'].get('id')}  ({s['work_dir']})")
            created += 1
        else:
            print(f"[FAIL] {s['script_name']}: {res.get('code')} {res.get('msg')}")
    print(f"\n合计：新建={created} 跳过={len(scripts) - created}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
