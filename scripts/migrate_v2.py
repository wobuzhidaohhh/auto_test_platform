"""v2 迁移（幂等、非破坏）：新增 business 表 + test_case 6 个功能用例字段。

不删任何数据。可重复执行。
运行： python scripts/migrate_v2.py
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from sqlalchemy import inspect, text  # noqa: E402

from app.core.config import settings  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.db.session import engine  # noqa: E402
import app.db.models  # noqa: F401,E402  注册模型

SCHEMA = settings.DB_NAME
NEW_COLUMNS = {
    "case_no": "VARCHAR(50) DEFAULT NULL COMMENT '用例编号'",
    "module": "VARCHAR(100) DEFAULT NULL COMMENT '所属模块'",
    "precondition": "VARCHAR(500) DEFAULT NULL COMMENT '前置条件'",
    "steps": "TEXT DEFAULT NULL COMMENT '操作步骤'",
    "expected": "TEXT DEFAULT NULL COMMENT '预期结果'",
    "actual": "TEXT DEFAULT NULL COMMENT '实际结果'",
}


def main() -> int:
    with engine.begin() as conn:
        if "business" not in inspect(conn).get_table_names(schema=SCHEMA):
            Base.metadata.tables["business"].create(bind=conn)
            print("[+] 已创建表 `business`")
        else:
            print("[=] 表 `business` 已存在，跳过")

        existing = {c["name"] for c in inspect(conn).get_columns("test_case", schema=SCHEMA)}
        for col, ddl in NEW_COLUMNS.items():
            if col in existing:
                print(f"[=] test_case.{col} 已存在，跳过")
                continue
            conn.execute(text(f"ALTER TABLE `test_case` ADD COLUMN `{col}` {ddl}"))
            print(f"[+] 已新增 test_case.{col}")

    with engine.connect() as conn:
        n_tables = conn.execute(
            text("SELECT COUNT(*) FROM information_schema.TABLES WHERE TABLE_SCHEMA=:s AND TABLE_TYPE='BASE TABLE'"),
            {"s": SCHEMA},
        ).scalar_one()
        cols = [c[0] for c in conn.execute(
            text("SELECT COLUMN_NAME FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=:s AND TABLE_NAME='test_case' ORDER BY ORDINAL_POSITION"),
            {"s": SCHEMA},
        ).all()]
    print(f"[check] 表数量={n_tables}；test_case 列={cols}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
