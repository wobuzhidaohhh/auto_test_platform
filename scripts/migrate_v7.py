"""v7 迁移（幂等、非破坏）：task_record 增加 session_id（对话式探索/多轮会话）。

运行： python scripts/migrate_v7.py
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from sqlalchemy import inspect, text  # noqa: E402

from app.core.config import settings  # noqa: E402
from app.db.session import engine  # noqa: E402

SCHEMA = settings.DB_NAME
NEW_COLUMNS = {
    "session_id": "VARCHAR(64) DEFAULT NULL COMMENT '对话会话id(对话式探索/分析用)'",
}


def main() -> int:
    insp = inspect(engine)
    with engine.begin() as conn:
        existing = {c["name"] for c in insp.get_columns("task_record", schema=SCHEMA)}
        for col, ddl in NEW_COLUMNS.items():
            if col in existing:
                print(f"[=] task_record.{col} 已存在，跳过")
                continue
            conn.execute(text(f"ALTER TABLE `task_record` ADD COLUMN `{col}` {ddl}"))
            print(f"[+] 已新增 task_record.{col}")
        idx = {i["name"] for i in insp.get_indexes("task_record", schema=SCHEMA)}
        if "idx_session" not in idx:
            conn.execute(text("ALTER TABLE `task_record` ADD INDEX `idx_session` (`session_id`)"))
            print("[+] 已新增索引 idx_session")

    with engine.connect() as conn:
        cols = [c[0] for c in conn.execute(
            text("SELECT COLUMN_NAME FROM information_schema.COLUMNS "
                 "WHERE TABLE_SCHEMA=:s AND TABLE_NAME='task_record' ORDER BY ORDINAL_POSITION"),
            {"s": SCHEMA},
        ).all()]
    print(f"[check] task_record 列={cols}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
