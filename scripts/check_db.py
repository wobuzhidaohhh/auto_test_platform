"""数据库连接自检。

运行： python scripts/check_db.py
说明：读取 .env / 环境变量拼接连接串并探测连通性；连不上会给出明确提示。
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from app.core.config import settings  # noqa: E402
from app.db.session import check_connection  # noqa: E402


def main() -> int:
    print(f"目标连接串: {settings.database_url}")
    ok, msg = check_connection()
    print(("[OK] " if ok else "[FAIL] ") + msg)
    if not ok:
        print("提示：请确认 MySQL 已启动、已执行 sql/init.sql 建库，且 .env 中的账号密码正确。")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
