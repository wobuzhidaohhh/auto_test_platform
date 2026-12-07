"""建表脚本自测校验器（Step 1 自测用）。

校验 sql/init.sql：
  1) 用 sqlglot 以 MySQL 方言解析全文，捕获语法错误；
  2) 结构化断言：表/字段清单、主键自增、字段注释、json 类型、
     datetime 默认当前时间、索引(business_code / 外键关联字段)、枚举注释。

运行： python scripts/validate_schema.py
"""
import re
import sys
import pathlib

SQL_PATH = (
    pathlib.Path(sys.argv[1])
    if len(sys.argv) > 1
    else pathlib.Path(__file__).resolve().parent.parent / "sql" / "init.sql"
)

EXPECTED_TABLES = {
    "business": ["id", "business_code", "business_name", "description", "create_user", "create_time"],
    "environment": ["id", "env_name", "base_url", "headers", "remark", "create_user", "create_time"],
    "snapshot_chain": ["id", "chain_name", "business_code", "description", "version", "create_user", "create_time"],
    "snapshot_node": ["id", "chain_id", "sort", "api_path", "method", "request_body", "param_map", "description"],
    "test_case": ["id", "case_name", "case_type", "business_code", "api_path", "method",
                  "request_body", "expect_result", "rule_group", "legacy_no", "priority",
                  "input_fields", "output_fields", "case_no", "module", "feature_point", "precondition",
                  "steps", "expected", "actual", "remark", "create_time"],
    "script_info": ["id", "script_name", "script_type", "script_content", "script_source",
                    "work_dir", "run_command", "setup_command", "env_vars", "report_glob",
                    "cron_expr", "remark", "create_time"],
    "task_record": ["id", "task_type", "rel_id", "env_id", "status", "run_log", "report",
                    "ai_analysis", "feishu_send_status", "start_time", "end_time"],
    "ai_generation_record": ["id", "business_code", "prompt", "model_name", "ai_raw_output",
                             "status", "error_message", "snapshot_id", "case_id", "create_user", "create_time"],
    "feishu_doc_check_record": ["id", "business_code", "doc_url", "old_doc_content", "new_doc_content",
                                "change_detail", "affected_api_list", "affected_snapshot_ids",
                                "affected_case_ids", "check_status", "create_user", "create_time"],
}

JSON_COLUMNS = {
    ("environment", "headers"),
    ("snapshot_node", "request_body"), ("snapshot_node", "param_map"),
    ("test_case", "request_body"), ("test_case", "expect_result"),
    ("script_info", "env_vars"),
    ("task_record", "report"),
    ("ai_generation_record", "ai_raw_output"),
    ("feishu_doc_check_record", "change_detail"), ("feishu_doc_check_record", "affected_api_list"),
    ("feishu_doc_check_record", "affected_snapshot_ids"), ("feishu_doc_check_record", "affected_case_ids"),
}

DATETIME_DEFAULT_NOW = {
    ("business", "create_time"),
    ("environment", "create_time"), ("snapshot_chain", "create_time"), ("test_case", "create_time"),
    ("script_info", "create_time"), ("task_record", "start_time"), ("ai_generation_record", "create_time"),
    ("feishu_doc_check_record", "create_time"),
}

BUSINESS_CODE_TABLES = {"business", "snapshot_chain", "test_case", "ai_generation_record", "feishu_doc_check_record"}

FK_INDEXES = {
    ("snapshot_node", "chain_id"),
    ("task_record", "rel_id"), ("task_record", "env_id"),
    ("ai_generation_record", "snapshot_id"), ("ai_generation_record", "case_id"),
}

ENUM_SNIPPETS = ["待确认 / 成功 / 失败", "snapshot / case / script_interface / script_ui", "interface / ui"]


def main() -> int:
    errors = []
    sql = SQL_PATH.read_text(encoding="utf-8")

    # ---- 1) MySQL 方言语法解析 ----
    try:
        import sqlglot
    except ImportError:
        print("!! 未安装 sqlglot，请先执行: python -m pip install sqlglot")
        return 2
    try:
        statements = [s for s in sqlglot.parse(sql, read="mysql") if s is not None]
        print(f"[1] sqlglot(MySQL) 语法解析通过，共 {len(statements)} 条语句")
    except Exception as exc:  # noqa: BLE001
        print(f"[1] sqlglot 语法解析失败: {exc}")
        return 1

    # ---- 2) 结构化断言 ----
    tables = {}
    for m in re.finditer(r"CREATE TABLE `([a-z_]+)` \((.*?)\n\) ENGINE", sql, re.S):
        tables[m.group(1)] = m.group(2)
    print(f"[2] 解析到建表语句 {len(tables)} 张: {', '.join(sorted(tables))}")

    missing = set(EXPECTED_TABLES) - set(tables)
    extra = set(tables) - set(EXPECTED_TABLES)
    if missing:
        errors.append(f"缺少表: {sorted(missing)}")
    if extra:
        errors.append(f"多出表: {sorted(extra)}")

    for table, expected_cols in EXPECTED_TABLES.items():
        if table not in tables:
            continue
        body = tables[table]
        cols, pk_cols, index_cols, has_auto_inc = [], set(), set(), False
        for raw in body.splitlines():
            line = raw.strip()
            col = re.match(r"`(\w+)`\s+[A-Za-z]", line)
            if col:
                cols.append(col.group(1))
                if "COMMENT" not in line:
                    errors.append(f"[{table}] 字段 `{col.group(1)}` 缺少注释")
                if "AUTO_INCREMENT" in line:
                    has_auto_inc = True
            elif line.upper().startswith("PRIMARY KEY"):
                pk_cols |= set(re.findall(r"`(\w+)`", line))
            elif line.upper().startswith(("KEY", "UNIQUE KEY", "INDEX", "FULLTEXT")):
                index_cols |= set(re.findall(r"`(\w+)`", line.split("(")[-1]))

        if cols != expected_cols:
            errors.append(f"[{table}] 字段不一致\n     期望: {expected_cols}\n     实际: {cols}")
        if pk_cols != {"id"}:
            errors.append(f"[{table}] 主键应为 id，实际: {sorted(pk_cols)}")
        if not has_auto_inc:
            errors.append(f"[{table}] 主键未使用 AUTO_INCREMENT")

        for cname in expected_cols:
            line = next((ln for ln in body.splitlines() if re.match(rf"\s*`{cname}`\s", ln)), "")
            if (table, cname) in JSON_COLUMNS and not re.search(r"\bJSON\b", line):
                errors.append(f"[{table}.{cname}] 应为 json 类型")
            if (table, cname) in DATETIME_DEFAULT_NOW and "DEFAULT CURRENT_TIMESTAMP" not in line:
                errors.append(f"[{table}.{cname}] 缺少 DEFAULT CURRENT_TIMESTAMP")

        if table in BUSINESS_CODE_TABLES and "business_code" not in index_cols:
            errors.append(f"[{table}] business_code 缺少索引")
        for tbl, col_ in FK_INDEXES:
            if tbl == table and col_ not in index_cols:
                errors.append(f"[{table}] 外键关联字段 `{col_}` 缺少索引")

    for snippet in ENUM_SNIPPETS:
        if snippet not in sql:
            errors.append(f"缺少枚举约定注释: {snippet}")

    if sql.count("ENGINE = InnoDB") < len(EXPECTED_TABLES):
        errors.append("并非所有表都使用 InnoDB")
    if sql.count("DEFAULT CHARSET = utf8mb4") < len(EXPECTED_TABLES):
        errors.append("并非所有表都使用 utf8mb4")

    print()
    if errors:
        print(f"[FAIL] 校验未通过，共 {len(errors)} 处问题：")
        for e in errors:
            print("   - " + e)
        return 1
    print(f"[PASS] 全部校验通过：{len(EXPECTED_TABLES)} 张表 / 字段 / 注释 / 自增主键 / json / datetime / 索引 均符合要求")
    return 0


if __name__ == "__main__":
    sys.exit(main())
