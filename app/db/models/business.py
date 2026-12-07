"""business 业务表。"""
from datetime import datetime

from sqlalchemy import DateTime, Index, String, text
from sqlalchemy.dialects.mysql import BIGINT
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Business(Base):
    __tablename__ = "business"
    __table_args__ = (
        Index("uk_business_code", "business_code", unique=True),
        {"comment": "业务表"},
    )

    id: Mapped[int] = mapped_column(
        BIGINT(unsigned=True), primary_key=True, autoincrement=True, comment="主键id"
    )
    business_code: Mapped[str] = mapped_column(String(64), nullable=False, comment="业务编码(唯一)")
    business_name: Mapped[str] = mapped_column(String(200), nullable=False, comment="业务名称")
    description: Mapped[str | None] = mapped_column(String(500), nullable=True, comment="业务描述")
    create_user: Mapped[str | None] = mapped_column(String(50), nullable=True, comment="创建人")
    create_time: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=text("CURRENT_TIMESTAMP"), comment="创建时间"
    )
