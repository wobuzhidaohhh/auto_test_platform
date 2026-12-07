"""script_info 回归脚本表（接口 / UI 共用）。"""
from datetime import datetime

from sqlalchemy import DateTime, Index, String, text
from sqlalchemy.dialects.mysql import BIGINT, JSON, LONGTEXT
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class ScriptInfo(Base):
    __tablename__ = "script_info"
    __table_args__ = (
        Index("idx_script_type", "script_type"),
        {"comment": "回归脚本表(接口/UI共用)"},
    )

    id: Mapped[int] = mapped_column(
        BIGINT(unsigned=True), primary_key=True, autoincrement=True, comment="主键id"
    )
    script_name: Mapped[str] = mapped_column(String(200), nullable=False, comment="脚本名称")
    script_type: Mapped[str] = mapped_column(
        String(20), nullable=False, comment="脚本类型：interface接口/ui"
    )
    script_content: Mapped[str] = mapped_column(LONGTEXT, nullable=False, comment="脚本内容")
    script_source: Mapped[str] = mapped_column(
        String(20), nullable=False, server_default=text("'text'"),
        comment="脚本来源：text代码/path本地目录/git仓库",
    )
    work_dir: Mapped[str | None] = mapped_column(
        String(500), nullable=True, comment="path=项目目录；git=仓库地址(可用#分支)"
    )
    run_command: Mapped[str | None] = mapped_column(
        String(500), nullable=True, comment="入口命令，如 python -m xxx.main"
    )
    setup_command: Mapped[str | None] = mapped_column(
        String(500), nullable=True, comment="执行前命令(可选)，如 pip install -r requirements.txt"
    )
    env_vars: Mapped[dict | None] = mapped_column(
        JSON, nullable=True, comment="额外环境变量(JSON)，注入脚本进程"
    )
    report_glob: Mapped[str | None] = mapped_column(
        String(200), nullable=True, comment="执行后收集的产物(glob，相对项目目录)"
    )
    cron_expr: Mapped[str | None] = mapped_column(
        String(50), nullable=True, comment="定时表达式(cron，二期启用)"
    )
    remark: Mapped[str | None] = mapped_column(String(500), nullable=True, comment="备注")
    create_time: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=text("CURRENT_TIMESTAMP"), comment="创建时间"
    )
