"""feishu_doc_check_record 飞书巡检相关 Pydantic 模型。"""
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class FeishuCheckIn(BaseModel):
    business_code: str = Field(..., max_length=64)
    doc_url: str = Field(..., max_length=500, description="飞书文档地址")
    create_user: str | None = Field(None, max_length=50)
    mock_new_content: str | None = Field(None, description="调试用：直接指定本次拉取到的文档内容")


class FeishuConfirmIn(BaseModel):
    mode: Literal["all", "partial"] = Field("partial", description="all 整条覆盖 / partial 仅更新受影响项")
    create_user: str | None = Field(None, max_length=50)


class FeishuRecordItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    business_code: str
    doc_url: str
    old_doc_content: str | None = None
    new_doc_content: str | None = None
    change_detail: list | dict | None = None
    affected_api_list: list | None = None
    affected_snapshot_ids: list | None = None
    affected_case_ids: list | None = None
    check_status: str
    create_user: str | None = None
    create_time: datetime | None = None
