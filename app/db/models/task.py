"""task_record 任务执行记录表（快照/用例/脚本统一执行记录）。"""
from datetime import datetime

from sqlalchemy import DateTime, Index, String, Text, text
from sqlalchemy.dialects.mysql import BIGINT, JSON, LONGTEXT, TINYINT
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class TaskRecord(Base):
    __tablename__ = "task_record"
    __table_args__ = (
        Index("idx_task_type", "task_type"),
        Index("idx_rel_id", "rel_id"),
        Index("idx_env_id", "env_id"),
        Index("idx_session", "session_id"),
        Index("idx_type_rel", "task_type", "rel_id"),
        {"comment": "任务执行记录表"},
    )

    id: Mapped[int] = mapped_column(
        BIGINT(unsigned=True), primary_key=True, autoincrement=True, comment="主键id"
    )
    task_type: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        comment="任务类型：snapshot快照/case用例/script_interface接口脚本/script_ui ui脚本",
    )
    rel_id: Mapped[int] = mapped_column(
        BIGINT(unsigned=True), nullable=False, comment="关联业务id(快照链路id/用例id/脚本id)"
    )
    env_id: Mapped[int | None] = mapped_column(
        BIGINT(unsigned=True), nullable=True, comment="执行环境id(environment.id)"
    )
    session_id: Mapped[str | None] = mapped_column(
        String(64), nullable=True, comment="对话会话id(对话式探索/分析用；同一会话的多次提问共用)"
    )
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, server_default=text("'待确认'"), comment="任务状态：待确认/执行中/成功/失败"
    )
    run_log: Mapped[str | None] = mapped_column(LONGTEXT, nullable=True, comment="执行日志(text)")
    report: Mapped[dict | None] = mapped_column(JSON, nullable=True, comment="执行报告(json)")
    ai_analysis: Mapped[str | None] = mapped_column(Text, nullable=True, comment="AI分析结果/风险总结(text)")
    feishu_send_status: Mapped[int] = mapped_column(
        TINYINT, nullable=False, server_default=text("0"), comment="飞书推送状态：0未推送/1已推送/2推送失败"
    )
    start_time: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=text("CURRENT_TIMESTAMP"), comment="开始时间"
    )
    end_time: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, comment="结束时间")
