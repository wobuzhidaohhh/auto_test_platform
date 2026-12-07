"""business 业务 Pydantic 模型。"""
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class BusinessCreate(BaseModel):
    business_code: str = Field(..., max_length=64)
    business_name: str = Field(..., max_length=200)
    description: str | None = Field(None, max_length=500)
    create_user: str | None = Field(None, max_length=50)


class BusinessUpdate(BaseModel):
    business_name: str | None = Field(None, max_length=200)
    description: str | None = Field(None, max_length=500)
    create_user: str | None = Field(None, max_length=50)


class BusinessItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    business_code: str
    business_name: str
    description: str | None = None
    create_user: str | None = None
    create_time: datetime | None = None


class BusinessOverviewItem(BaseModel):
    """业务列表项：带用例数 / 快照版本数。"""

    business_code: str
    business_name: str
    description: str | None = None
    functional_count: int = 0
    interface_count: int = 0
    snapshot_versions: int = 0
    latest_version: str | None = None
    latest_chain_name: str | None = None
