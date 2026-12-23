# -*- coding: utf-8 -*-
"""回填：给已有的 AI 报告补做「接口真实性核对」段（幂等，可重复运行）。

运行：python scripts/backfill_interface_check.py
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from app.crud import task as task_crud  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402
from app.services.agent_loop import _annotate_interfaces, _pfpt_whitelist  # noqa: E402


def main() -> int:
    whitelist = _pfpt_whitelist()
    print(f"白名单接口数={len(whitelist)}")
    done = 0
    with SessionLocal() as db:
        for r in task_crud.list_all(db, task_type="agent", limit=500):
            rep = dict(r.report or {})
            if rep.get("interface_checked"):
                continue
            final = r.ai_analysis or ""
            if not final.strip():
                continue
            annotated, known, unknown = _annotate_interfaces(final, whitelist)
            rep["known_paths"] = known
            rep["unverified_paths"] = unknown
            rep["interface_checked"] = True
            r.ai_analysis = annotated
            r.report = rep
            db.commit()
            done += 1
            print(f"[ok] #{r.id} known={len(known)} unverified={len(unknown)}")
    print(f"\n回填完成，共 {done} 份报告")
    return 0


if __name__ == "__main__":
    sys.exit(main())
