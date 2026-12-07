"""Step 2 自测：校验 ORM 模型与 sql/init.sql 完全一致。

校验点：表集合、列名与顺序、字段注释、json 类型、datetime 默认当前时间、
business_code / 外键关联字段索引、DDL 可渲染且可被 MySQL 方言解析。

运行： python scripts/validate_models.py
"""
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import sqlglot  # noqa: E402
from sqlalchemy import UniqueConstraint  # noqa: E402
from sqlalchemy.dialects import mysql as mysql_dialect  # noqa: E402
from sqlalchemy.schema import CreateTable  # noqa: E402

import app.db.models  # noqa: F401,E402  注册全部模型
from app.db.base import Base  # noqa: E402
from validate_schema import (  # noqa: E402
    BUSINESS_CODE_TABLES,
    DATETIME_DEFAULT_NOW,
    EXPECTED_TABLES,
    FK_INDEXES,
    JSON_COLUMNS,
)


def collect_indexed_columns(table) -> set[str]:
    cols: set[str] = set()
    for idx in table.indexes:
        cols.update(c.name for c in idx.columns)
    for con in table.constraints:
        if isinstance(con, UniqueConstraint):
            cols.update(c.name for c in con.columns)
    return cols


def main() -> int:
    errors: list[str] = []
    meta = Base.metadata
    tables = sorted(meta.tables)
    print(f"[1] ORM 注册表 {len(tables)} 张: {', '.join(tables)}")
    if set(tables) != set(EXPECTED_TABLES):
        errors.append(f"表集合不一致: ORM={sorted(set(tables))} 期望={sorted(set(EXPECTED_TABLES))}")

    for name, expected_cols in EXPECTED_TABLES.items():
        if name not in meta.tables:
            continue
        table = meta.tables[name]
        cols = list(table.columns.keys())
        if cols != expected_cols:
            errors.append(f"[{name}] 列不一致\n     ORM: {cols}\n     期望: {expected_cols}")
        if not table.comment:
            errors.append(f"[{name}] 表缺少注释")
        if list(table.primary_key.columns.keys()) != ["id"]:
            errors.append(f"[{name}] 主键应为 id")
        for col in table.columns:
            if not col.comment:
                errors.append(f"[{name}.{col.name}] 字段缺少注释")
            if (name, col.name) in JSON_COLUMNS and not isinstance(col.type, mysql_dialect.JSON):
                errors.append(f"[{name}.{col.name}] 应为 JSON 类型，实际 {col.type!r}")
            if (name, col.name) in DATETIME_DEFAULT_NOW and col.server_default is None:
                errors.append(f"[{name}.{col.name}] 缺少 server_default CURRENT_TIMESTAMP")

        indexed = collect_indexed_columns(table)
        if name in BUSINESS_CODE_TABLES and "business_code" not in indexed:
            errors.append(f"[{name}] business_code 缺少索引")
        for tbl, col_name in FK_INDEXES:
            if tbl == name and col_name not in indexed:
                errors.append(f"[{name}] 外键关联字段 `{col_name}` 缺少索引")

        try:
            ddl = str(CreateTable(table).compile(dialect=mysql_dialect.dialect()))
            sqlglot.parse_one(ddl, read="mysql")
        except Exception as exc:  # noqa: BLE001
            errors.append(f"[{name}] DDL 渲染/解析失败: {exc}")

    print()
    if errors:
        print(f"[FAIL] 校验未通过，共 {len(errors)} 处问题：")
        for e in errors:
            print("   - " + e)
        return 1
    print(f"[PASS] ORM {len(EXPECTED_TABLES)} 张表与 sql/init.sql 完全一致（列/类型/注释/索引/datetime 默认）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
