"""environment 环境模块的 Pydantic 模型。

约定（demo.md §3）：列表接口不返回完整 headers，详情才返回。
"""
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class EnvironmentBase(BaseModel):
    env_name: str = Field(..., max_length=100, description="环境名称")
    base_url: str = Field(..., max_length=255, description="环境基础地址")
    headers: dict | None = Field(None, description="公共请求头 / Token")
    remark: str | None = Field(None, max_length=500, description="备注")
    create_user: str | None = Field(None, max_length=50, description="创建人")


class EnvironmentCreate(EnvironmentBase):
    pass


class EnvironmentUpdate(BaseModel):
    env_name: str | None = Field(None, max_length=100)
    base_url: str | None = Field(None, max_length=255)
    headers: dict | None = None
    remark: str | None = Field(None, max_length=500)
    create_user: str | None = Field(None, max_length=50)


class EnvironmentListItem(BaseModel):
    """列表项：不含 headers。"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    env_name: str
    base_url: str
    remark: str | None = None
    create_user: str | None = None
    create_time: datetime | None = None


class EnvironmentDetail(BaseModel):
    """详情：含 headers。"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    env_name: str
    base_url: str
    headers: dict | None = None
    remark: str | None = None
    create_user: str | None = None
    create_time: datetime | None = None
