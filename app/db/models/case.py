"""test_case 测试用例表（接口自动化 / 功能测试）。"""
from datetime import datetime

from sqlalchemy import DateTime, Index, String, Text, text
from sqlalchemy.dialects.mysql import BIGINT, JSON
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class TestCase(Base):
    __tablename__ = "test_case"
    __table_args__ = (
        Index("idx_business_code", "business_code"),
        Index("idx_case_type", "case_type"),
        Index("idx_bc_type", "business_code", "case_type"),
        {"comment": "测试用例表"},
    )

    id: Mapped[int] = mapped_column(
        BIGINT(unsigned=True), primary_key=True, autoincrement=True, comment="主键id"
    )
    case_name: Mapped[str] = mapped_column(String(200), nullable=False, comment="用例名称")
    case_type: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        server_default=text("'interface'"),
        comment="用例类型：interface接口自动化/functional功能测试",
    )
    business_code: Mapped[str] = mapped_column(String(64), nullable=False, comment="业务编码")
    api_path: Mapped[str | None] = mapped_column(
        String(255), nullable=True, comment="接口路径(功能测试用例为空)"
    )
    method: Mapped[str | None] = mapped_column(
        String(10), nullable=True, comment="请求方法(功能测试用例为空)"
    )
    request_body: Mapped[dict | None] = mapped_column(
        JSON, nullable=True, comment="请求体(json；功能测试用例可存前置条件/测试步骤)"
    )
    expect_result: Mapped[dict | None] = mapped_column(
        JSON, nullable=True, comment="预期结果(json；接口用例断言)"
    )
    rule_group: Mapped[str | None] = mapped_column(String(200), nullable=True, comment="规则分组")
    legacy_no: Mapped[str | None] = mapped_column(String(100), nullable=True, comment="关联老逻辑编号")
    priority: Mapped[str | None] = mapped_column(String(20), nullable=True, comment="优先级")
    input_fields: Mapped[list | None] = mapped_column(JSON, nullable=True, comment="入参字段(有序；决定表格展示的入参列)")
    output_fields: Mapped[list | None] = mapped_column(JSON, nullable=True, comment="预期出参字段(有序；决定表格展示的出参列)")
    case_no: Mapped[str | None] = mapped_column(String(50), nullable=True, comment="用例编号")
    module: Mapped[str | None] = mapped_column(String(100), nullable=True, comment="所属模块")
    feature_point: Mapped[str | None] = mapped_column(String(200), nullable=True, comment="功能点")
    precondition: Mapped[str | None] = mapped_column(String(500), nullable=True, comment="前置条件")
    steps: Mapped[str | None] = mapped_column(Text, nullable=True, comment="操作步骤")
    expected: Mapped[str | None] = mapped_column(Text, nullable=True, comment="预期结果")
    actual: Mapped[str | None] = mapped_column(Text, nullable=True, comment="实际结果")
    remark: Mapped[str | None] = mapped_column(String(500), nullable=True, comment="备注")
    create_time: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=text("CURRENT_TIMESTAMP"), comment="创建时间"
    )
