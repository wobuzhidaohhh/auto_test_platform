"""Step 2 真实库自测：建库 -> 执行 sql/init.sql -> 用 information_schema 校验落地结构。

运行： python scripts/verify_db.py [--force]
安全：若 auto_test_platform 已存在且任意表有数据，默认中止；确认可覆盖加 --force。
"""
import pathlib
import sys
from urllib.parse import quote_plus

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from sqlalchemy import create_engine, text  # noqa: E402

from app.core.config import settings  # noqa: E402
from validate_schema import (  # noqa: E402
    BUSINESS_CODE_TABLES,
    DATETIME_DEFAULT_NOW,
    EXPECTED_TABLES,
    FK_INDEXES,
    JSON_COLUMNS,
)

FORCE = "--force" in sys.argv
SCHEMA = settings.DB_NAME
SQL_FILE = ROOT / "sql" / "init.sql"


def split_statements(sql_text: str) -> list[str]:
    """按行切分语句（每句以 ; 结尾），跳过空行与 -- 注释。"""
    stmts, buf = [], []
    for line in sql_text.splitlines():
        s = line.strip()
        if not s or s.startswith("--"):
            continue
        buf.append(line)
        if s.endswith(";"):
            stmts.append("\n".join(buf))
            buf = []
    return stmts


def main() -> int:
    errors: list[str] = []
    url = (
        f"mysql+pymysql://{settings.DB_USER}:{quote_plus(settings.DB_PASSWORD)}"
        f"@{settings.DB_HOST}:{settings.DB_PORT}/?charset={settings.DB_CHARSET}"
    )
    eng = create_engine(url, future=True)

    # 0) 现状检查（防误删）
    with eng.connect() as conn:
        dbs = {r[0] for r in conn.execute(text("SHOW DATABASES"))}
        print(f"[0] 服务器现有库: {sorted(dbs)}")
        if SCHEMA in dbs:
            tbls = [r[0] for r in conn.execute(text(f"SHOW TABLES FROM `{SCHEMA}`"))]
            total = sum(
                conn.execute(text(f"SELECT COUNT(*) FROM `{SCHEMA}`.`{t}`")).scalar_one() for t in tbls
            )
            print(f"[0] {SCHEMA} 现有表: {tbls}，共 {total} 行数据")
            if total and not FORCE:
                print("[ABORT] 目标库已有数据，为避免误删已中止；确认可覆盖请加 --force")
                return 2

    # 1) 执行 init.sql（AUTOCOMMIT，DDL 立即生效）
    stmts = split_statements(SQL_FILE.read_text(encoding="utf-8"))
    with eng.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
        for st in stmts:
            conn.exec_driver_sql(st)
    print(f"[1] 执行 init.sql 完成，共 {len(stmts)} 条语句")

    # 2) 读取落地结构
    with eng.connect() as conn:
        t_rows = conn.execute(
            text(
                "SELECT TABLE_NAME, TABLE_COMMENT, ENGINE, TABLE_COLLATION "
                "FROM information_schema.TABLES WHERE TABLE_SCHEMA=:s"
            ),
            {"s": SCHEMA},
        ).all()
        c_rows = conn.execute(
            text(
                "SELECT TABLE_NAME, COLUMN_NAME, COLUMN_TYPE, IS_NULLABLE, COLUMN_DEFAULT, EXTRA, COLUMN_COMMENT "
                "FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=:s ORDER BY TABLE_NAME, ORDINAL_POSITION"
            ),
            {"s": SCHEMA},
        ).all()
        s_rows = conn.execute(
            text(
                "SELECT TABLE_NAME, INDEX_NAME, COLUMN_NAME FROM information_schema.STATISTICS "
                "WHERE TABLE_SCHEMA=:s"
            ),
            {"s": SCHEMA},
        ).all()

    tables = {r[0]: r for r in t_rows}
    cols: dict[str, list] = {}
    for t, c, ctype, nullable, default, extra, comment in c_rows:
        cols.setdefault(t, []).append((c, ctype, nullable, default, extra, comment))
    pk: dict[str, list] = {}
    indexed: dict[str, set] = {}
    for t, iname, cname in s_rows:
        if iname == "PRIMARY":
            pk.setdefault(t, []).append(cname)
        indexed.setdefault(t, set()).add(cname)

    print(f"[2] 实际落地 {len(tables)} 张表: {', '.join(sorted(tables))}")

    # 3) 逐项断言
    if set(tables) != set(EXPECTED_TABLES):
        errors.append(f"表集合不一致: 实际={sorted(tables)} 期望={sorted(EXPECTED_TABLES)}")

    for name, exp_cols in EXPECTED_TABLES.items():
        if name not in tables:
            continue
        _, tcomment, engine_name, collation = tables[name]
        if not tcomment:
            errors.append(f"[{name}] 表注释为空")
        if engine_name != "InnoDB":
            errors.append(f"[{name}] 引擎应为 InnoDB，实际 {engine_name}")
        if not (collation or "").startswith("utf8mb4"):
            errors.append(f"[{name}] 字符集应为 utf8mb4，实际 {collation}")
        if pk.get(name) != ["id"]:
            errors.append(f"[{name}] 主键应为 id，实际 {pk.get(name)}")

        actual = cols.get(name, [])
        if [c[0] for c in actual] != exp_cols:
            errors.append(f"[{name}] 列不一致\n     实际: {[c[0] for c in actual]}\n     期望: {exp_cols}")
        by_name = {c[0]: c for c in actual}
        for cn in exp_cols:
            row = by_name.get(cn)
            if not row:
                continue
            _, ctype, _nullable, default, _extra, comment = row
            if not comment:
                errors.append(f"[{name}.{cn}] 字段注释为空")
            if (name, cn) in JSON_COLUMNS and ctype != "json":
                errors.append(f"[{name}.{cn}] 应为 json，实际 {ctype}")
            if (name, cn) in DATETIME_DEFAULT_NOW and (default or "").upper() != "CURRENT_TIMESTAMP":
                errors.append(f"[{name}.{cn}] 默认值应为 CURRENT_TIMESTAMP，实际 {default!r}")
        id_row = by_name.get("id")
        if not id_row or "auto_increment" not in (id_row[4] or ""):
            errors.append(f"[{name}.id] 缺少 AUTO_INCREMENT")

        idx_cols = indexed.get(name, set())
        if name in BUSINESS_CODE_TABLES and "business_code" not in idx_cols:
            errors.append(f"[{name}] business_code 缺少索引")
        for tbl, col_ in FK_INDEXES:
            if tbl == name and col_ not in idx_cols:
                errors.append(f"[{name}] 外键关联字段 `{col_}` 缺少索引")

    print()
    if errors:
        print(f"[FAIL] 真实库校验未通过，共 {len(errors)} 处问题：")
        for e in errors:
            print("   - " + e)
        return 1
    print(f"[PASS] 真实库 {SCHEMA} 建表成功：8 张表/字段/类型/注释/索引/json/datetime 默认全部符合")
    return 0


if __name__ == "__main__":
    sys.exit(main())
