"""ai_generation_record AI 生成记录表（AI 生成留痕，人工确认后才落库业务表）。"""
from datetime import datetime

from sqlalchemy import DateTime, Index, String, Text, text
from sqlalchemy.dialects.mysql import BIGINT, JSON
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class AiGenerationRecord(Base):
    __tablename__ = "ai_generation_record"
    __table_args__ = (
        Index("idx_business_code", "business_code"),
        Index("idx_snapshot_id", "snapshot_id"),
        Index("idx_case_id", "case_id"),
        Index("idx_status", "status"),
        {"comment": "AI生成记录表"},
    )

    id: Mapped[int] = mapped_column(
        BIGINT(unsigned=True), primary_key=True, autoincrement=True, comment="主键id"
    )
    business_code: Mapped[str] = mapped_column(String(64), nullable=False, comment="业务编码")
    prompt: Mapped[str | None] = mapped_column(Text, nullable=True, comment="输入提示词(prompt)")
    model_name: Mapped[str | None] = mapped_column(String(100), nullable=True, comment="模型名称(如 自研CodeM)")
    ai_raw_output: Mapped[dict | None] = mapped_column(JSON, nullable=True, comment="AI原始输出(json)")
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, server_default=text("'待确认'"), comment="状态：待确认/成功/失败"
    )
    error_message: Mapped[str | None] = mapped_column(String(1000), nullable=True, comment="错误信息")
    snapshot_id: Mapped[int | None] = mapped_column(
        BIGINT(unsigned=True), nullable=True, comment="关联快照链路id(snapshot_chain.id)"
    )
    case_id: Mapped[int | None] = mapped_column(
        BIGINT(unsigned=True), nullable=True, comment="关联测试用例id(test_case.id)"
    )
    create_user: Mapped[str | None] = mapped_column(String(50), nullable=True, comment="创建人")
    create_time: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=text("CURRENT_TIMESTAMP"), comment="创建时间"
    )
