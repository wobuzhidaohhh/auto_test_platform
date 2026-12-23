"""v6 迁移（幂等、非破坏）：snapshot_node 增加 base_url / headers（支持跨域链路）。

新增：base_url（节点自定义域名）、headers（节点自定义请求头）。
不删任何数据，可重复执行。运行： python scripts/migrate_v6.py
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from sqlalchemy import inspect, text  # noqa: E402

from app.core.config import settings  # noqa: E402
from app.db.session import engine  # noqa: E402

SCHEMA = settings.DB_NAME
NEW_COLUMNS = {
    "base_url": "VARCHAR(255) DEFAULT NULL COMMENT '节点自定义域名(留空用链路/环境的)；支持跨域链路'",
    "headers": "JSON DEFAULT NULL COMMENT '节点自定义请求头(与链路头合并)'",
}


def main() -> int:
    with engine.begin() as conn:
        existing = {c["name"] for c in inspect(conn).get_columns("snapshot_node", schema=SCHEMA)}
        for col, ddl in NEW_COLUMNS.items():
            if col in existing:
                print(f"[=] snapshot_node.{col} 已存在，跳过")
                continue
            conn.execute(text(f"ALTER TABLE `snapshot_node` ADD COLUMN `{col}` {ddl}"))
            print(f"[+] 已新增 snapshot_node.{col}")

    with engine.connect() as conn:
        cols = [c[0] for c in conn.execute(
            text("SELECT COLUMN_NAME FROM information_schema.COLUMNS "
                 "WHERE TABLE_SCHEMA=:s AND TABLE_NAME='snapshot_node' ORDER BY ORDINAL_POSITION"),
            {"s": SCHEMA},
        ).all()]
    print(f"[check] snapshot_node 列={cols}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
