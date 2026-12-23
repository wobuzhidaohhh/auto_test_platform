"""snapshot_chain / snapshot_node 快照链路相关 Pydantic 模型。"""
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class NodeIn(BaseModel):
    api_path: str = Field(..., description="接口路径，如 /api/order/create")
    method: str = Field("GET", description="请求方法")
    request_body: dict | None = Field(None, description="请求体")
    param_map: dict[str, str] | None = Field(None, description="上游取值映射 {下游字段: 来源}")
    base_url: str | None = Field(None, max_length=255, description="节点自定义域名(留空用链路/环境的)")
    headers: dict | None = Field(None, description="节点自定义请求头(与链路头合并)")
    description: str | None = None
    sort: int | None = Field(None, description="节点顺序，不传按提交顺序")


class NodeItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    chain_id: int
    sort: int
    api_path: str
    method: str
    request_body: dict | None = None
    param_map: dict | None = None
    base_url: str | None = None
    headers: dict | None = None
    description: str | None = None


class ChainCreate(BaseModel):
    chain_name: str = Field(..., max_length=100)
    business_code: str = Field(..., max_length=64)
    description: str | None = Field(None, max_length=500)
    version: str | None = Field(None, max_length=20, description="不传自动生成 v1.0")
    create_user: str | None = Field(None, max_length=50)
    nodes: list[NodeIn] = Field(default_factory=list)


class ChainUpdate(BaseModel):
    chain_name: str | None = None
    description: str | None = None
    create_user: str | None = None
    nodes: list[NodeIn] = Field(..., description="整条链路覆盖")


class NodePatch(BaseModel):
    api_path: str | None = None
    method: str | None = None
    request_body: dict | None = None
    param_map: dict | None = None
    base_url: str | None = None
    headers: dict | None = None
    description: str | None = None


class ChainListItem(BaseModel):
    id: int
    chain_name: str
    business_code: str
    description: str | None = None
    version: str
    create_user: str | None = None
    create_time: datetime | None = None
    node_count: int = 0


class ChainDetail(ChainListItem):
    nodes: list[NodeItem] = Field(default_factory=list)


class ChainExecuteIn(BaseModel):
    env_id: int | None = None
    base_url: str | None = None
    headers: dict | None = None
    stop_step: int | None = Field(None, ge=1, description="执行到第 N 个节点后停止；空=全部")
    timeout: int = Field(30, ge=1, le=600)
    stop_on_fail: bool = True
