"""environment 环境表。"""
from datetime import datetime

from sqlalchemy import DateTime, Index, String, text
from sqlalchemy.dialects.mysql import BIGINT, JSON
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Environment(Base):
    __tablename__ = "environment"
    __table_args__ = (
        Index("uk_env_name", "env_name", unique=True),
        {"comment": "环境表"},
    )

    id: Mapped[int] = mapped_column(
        BIGINT(unsigned=True), primary_key=True, autoincrement=True, comment="主键id"
    )
    env_name: Mapped[str] = mapped_column(String(100), nullable=False, comment="环境名称")
    base_url: Mapped[str] = mapped_column(String(255), nullable=False, comment="环境基础地址(base_url)")
    headers: Mapped[dict | None] = mapped_column(JSON, nullable=True, comment="公共请求头 / Token(json)")
    remark: Mapped[str | None] = mapped_column(String(500), nullable=True, comment="备注")
    create_user: Mapped[str | None] = mapped_column(String(50), nullable=True, comment="创建人")
    create_time: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=text("CURRENT_TIMESTAMP"), comment="创建时间"
    )
