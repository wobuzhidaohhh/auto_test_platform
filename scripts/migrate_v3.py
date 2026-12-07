"""v3 迁移（幂等、非破坏）：test_case 增加接口用例字段。

新增：rule_group / legacy_no / priority / input_fields / output_fields
不删任何数据。可重复执行。
运行： python scripts/migrate_v3.py
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from sqlalchemy import inspect, text  # noqa: E402

from app.core.config import settings  # noqa: E402
from app.db.session import engine  # noqa: E402

SCHEMA = settings.DB_NAME
NEW_COLUMNS = {
    "rule_group": "VARCHAR(200) DEFAULT NULL COMMENT '规则分组'",
    "legacy_no": "VARCHAR(100) DEFAULT NULL COMMENT '关联老逻辑编号'",
    "priority": "VARCHAR(20) DEFAULT NULL COMMENT '优先级'",
    "input_fields": "JSON DEFAULT NULL COMMENT '入参字段(有序；决定表格展示的入参列)'",
    "output_fields": "JSON DEFAULT NULL COMMENT '预期出参字段(有序；决定表格展示的出参列)'",
}


def main() -> int:
    with engine.begin() as conn:
        existing = {c["name"] for c in inspect(conn).get_columns("test_case", schema=SCHEMA)}
        for col, ddl in NEW_COLUMNS.items():
            if col in existing:
                print(f"[=] test_case.{col} 已存在，跳过")
                continue
            conn.execute(text(f"ALTER TABLE `test_case` ADD COLUMN `{col}` {ddl}"))
            print(f"[+] 已新增 test_case.{col}")

    with engine.connect() as conn:
        cols = [c[0] for c in conn.execute(
            text("SELECT COLUMN_NAME FROM information_schema.COLUMNS "
                 "WHERE TABLE_SCHEMA=:s AND TABLE_NAME='test_case' ORDER BY ORDINAL_POSITION"),
            {"s": SCHEMA},
        ).all()]
    print(f"[check] test_case 列={cols}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
