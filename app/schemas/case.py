"""test_case 测试用例库相关 Pydantic 模型。

case_type：interface 接口自动化用例（可执行） / functional 功能测试用例（仅存储）。
expect_result（接口用例）示例：
    {"status_code": 200, "json_path": {"data.orderNo": "A001"},
     "json_contains": {"data": {"status": "ok"}}}
"""
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

CaseType = Literal["interface", "functional"]


class CaseCreate(BaseModel):
    case_name: str = Field(..., max_length=200)
    case_type: CaseType = "interface"
    business_code: str = Field(..., max_length=64)
    api_path: str | None = Field(None, max_length=255, description="接口用例必填")
    method: str | None = Field(None, max_length=10, description="接口用例必填")
    request_body: dict | None = None
    expect_result: dict | None = None
    rule_group: str | None = Field(None, max_length=200, description="规则分组")
    legacy_no: str | None = Field(None, max_length=100, description="关联老逻辑编号")
    priority: str | None = Field(None, max_length=20, description="优先级")
    input_fields: list[str] | None = Field(None, description="入参字段(有序；表格展示的入参列)")
    output_fields: list[str] | None = Field(None, description="预期出参字段(有序；表格展示的出参列)")
    case_no: str | None = Field(None, max_length=50, description="用例编号(功能用例)")
    module: str | None = Field(None, max_length=100, description="所属模块")
    feature_point: str | None = Field(None, max_length=200, description="功能点")
    precondition: str | None = Field(None, max_length=500, description="前置条件")
    steps: str | None = Field(None, description="操作步骤")
    expected: str | None = Field(None, description="预期结果")
    actual: str | None = Field(None, description="实际结果")
    remark: str | None = Field(None, max_length=500)


class CaseUpdate(BaseModel):
    case_name: str | None = Field(None, max_length=200)
    case_type: CaseType | None = None
    business_code: str | None = Field(None, max_length=64)
    api_path: str | None = None
    method: str | None = None
    request_body: dict | None = None
    expect_result: dict | None = None
    rule_group: str | None = None
    legacy_no: str | None = None
    priority: str | None = None
    input_fields: list[str] | None = None
    output_fields: list[str] | None = None
    case_no: str | None = None
    module: str | None = None
    feature_point: str | None = None
    precondition: str | None = None
    steps: str | None = None
    expected: str | None = None
    actual: str | None = None
    remark: str | None = None


class CaseItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    case_name: str
    case_type: str
    business_code: str
    api_path: str | None = None
    method: str | None = None
    request_body: dict | None = None
    expect_result: dict | None = None
    rule_group: str | None = None
    legacy_no: str | None = None
    priority: str | None = None
    input_fields: list[str] | None = None
    output_fields: list[str] | None = None
    case_no: str | None = None
    module: str | None = None
    feature_point: str | None = None
    precondition: str | None = None
    steps: str | None = None
    expected: str | None = None
    actual: str | None = None
    remark: str | None = None
    create_time: datetime | None = None


class CaseExecuteIn(BaseModel):
    env_id: int | None = None
    base_url: str | None = None
    headers: dict | None = None
    timeout: int = Field(30, ge=1, le=600)


class CaseBatchExecuteIn(BaseModel):
    case_ids: list[int] = Field(..., min_length=1)
    env_id: int | None = None
    base_url: str | None = None
    headers: dict | None = None
    timeout: int = Field(30, ge=1, le=600)


class CaseBatchResult(BaseModel):
    total: int
    success: int
    failed: int
    skipped: int
    items: list[dict] = Field(default_factory=list)


class CaseBusinessExecuteIn(BaseModel):
    """按业务执行全部接口用例（业务级回归）。"""

    business_code: str
    env_id: int | None = None
    base_url: str | None = None
    headers: dict | None = None
    timeout: int = Field(30, ge=1, le=600)
