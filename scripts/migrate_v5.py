"""v5 迁移（幂等、非破坏）：script_info 增加「项目级脚本」字段。

新增：script_source / work_dir / run_command / setup_command / env_vars / report_glob
（用于支持「本地目录 / git 仓库」的项目级执行）。不删任何数据。可重复执行。
运行： python scripts/migrate_v5.py
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from sqlalchemy import inspect, text  # noqa: E402

from app.core.config import settings  # noqa: E402
from app.db.session import engine  # noqa: E402

SCHEMA = settings.DB_NAME
NEW_COLUMNS = {
    "script_source": "VARCHAR(20) NOT NULL DEFAULT 'text' COMMENT '脚本来源：text代码/path本地目录/git仓库'",
    "work_dir": "VARCHAR(500) DEFAULT NULL COMMENT 'path=项目目录；git=仓库地址(可用#分支)'",
    "run_command": "VARCHAR(500) DEFAULT NULL COMMENT '入口命令，如 python -m xxx.main'",
    "setup_command": "VARCHAR(500) DEFAULT NULL COMMENT '执行前命令(可选)，如 pip install -r requirements.txt'",
    "env_vars": "JSON DEFAULT NULL COMMENT '额外环境变量(JSON)，注入脚本进程'",
    "report_glob": "VARCHAR(200) DEFAULT NULL COMMENT '执行后收集的产物(glob，相对项目目录)'",
}


def main() -> int:
    with engine.begin() as conn:
        existing = {c["name"] for c in inspect(conn).get_columns("script_info", schema=SCHEMA)}
        for col, ddl in NEW_COLUMNS.items():
            if col in existing:
                print(f"[=] script_info.{col} 已存在，跳过")
                continue
            conn.execute(text(f"ALTER TABLE `script_info` ADD COLUMN `{col}` {ddl}"))
            print(f"[+] 已新增 script_info.{col}")

    with engine.connect() as conn:
        cols = [c[0] for c in conn.execute(
            text("SELECT COLUMN_NAME FROM information_schema.COLUMNS "
                 "WHERE TABLE_SCHEMA=:s AND TABLE_NAME='script_info' ORDER BY ORDINAL_POSITION"),
            {"s": SCHEMA},
        ).all()]
    print(f"[check] script_info 列={cols}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
