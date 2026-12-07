"""feishu_doc_check_record 飞书文档巡检记录表。"""
from datetime import datetime

from sqlalchemy import DateTime, Index, String, text
from sqlalchemy.dialects.mysql import BIGINT, JSON, LONGTEXT
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class FeishuDocCheckRecord(Base):
    __tablename__ = "feishu_doc_check_record"
    __table_args__ = (
        Index("idx_business_code", "business_code"),
        Index("idx_check_status", "check_status"),
        {"comment": "飞书文档巡检记录表"},
    )

    id: Mapped[int] = mapped_column(
        BIGINT(unsigned=True), primary_key=True, autoincrement=True, comment="主键id"
    )
    business_code: Mapped[str] = mapped_column(String(64), nullable=False, comment="业务编码")
    doc_url: Mapped[str] = mapped_column(String(500), nullable=False, comment="飞书文档地址")
    old_doc_content: Mapped[str | None] = mapped_column(LONGTEXT, nullable=True, comment="上一次巡检存档的文档内容")
    new_doc_content: Mapped[str | None] = mapped_column(LONGTEXT, nullable=True, comment="本次拉取的最新文档内容")
    change_detail: Mapped[dict | None] = mapped_column(
        JSON, nullable=True, comment="AI识别的变更详情(json：哪个接口改了、入参/出参变化)"
    )
    affected_api_list: Mapped[dict | None] = mapped_column(
        JSON, nullable=True, comment="受影响接口数组(method-path)"
    )
    affected_snapshot_ids: Mapped[dict | None] = mapped_column(
        JSON, nullable=True, comment="受影响快照id数组"
    )
    affected_case_ids: Mapped[dict | None] = mapped_column(JSON, nullable=True, comment="受影响用例id数组")
    check_status: Mapped[str] = mapped_column(
        String(20), nullable=False, server_default=text("'待处理'"), comment="巡检状态：待处理/已确认更新/忽略"
    )
    create_user: Mapped[str | None] = mapped_column(String(50), nullable=True, comment="创建人")
    create_time: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=text("CURRENT_TIMESTAMP"), comment="创建时间"
    )
