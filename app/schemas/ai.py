"""AI 生成模块 Pydantic 模型。"""
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class AiGenerateIn(BaseModel):
    business_code: str = Field(..., max_length=64)
    prompt: str = Field(..., description="业务提示词，如 生成采购链路和用例 / 巡检接口变更")
    project_url: str | None = Field(None, max_length=500, description="项目链接")
    create_user: str | None = Field(None, max_length=50)


class AiConfirmIn(BaseModel):
    record_id: int
    save_chain: bool = Field(True, description="是否保存新版链路快照")
    save_cases: bool = Field(True, description="是否保存用例到用例库")
    create_user: str | None = Field(None, max_length=50)


class AiConfirmOut(BaseModel):
    record_id: int
    status: str
    saved_snapshot_id: int | None = None
    saved_case_ids: list[int] = Field(default_factory=list)


class AiRecordItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    business_code: str
    prompt: str | None = None
    model_name: str | None = None
    ai_raw_output: dict | None = None
    status: str
    error_message: str | None = None
    snapshot_id: int | None = None
    case_id: int | None = None
    create_user: str | None = None
    create_time: datetime | None = None
