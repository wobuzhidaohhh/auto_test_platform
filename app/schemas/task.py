"""task_record 任务记录 / 执行引擎相关 Pydantic 模型。"""
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

TaskType = Literal["snapshot", "case", "script_interface", "script_ui"]


class StepIn(BaseModel):
    """执行链路中的单个步骤（调试/临时链路用）。"""

    api_path: str = Field(..., description="接口路径，如 /api/order/create")
    method: str = Field("GET", description="请求方法")
    request_body: dict | None = Field(None, description="请求体")
    headers: dict | None = Field(None, description="该步骤额外请求头")
    param_map: dict[str, str] | None = Field(None, description="上游取值映射：{下游字段: 来源}")
    description: str | None = None


class EngineRunIn(BaseModel):
    steps: list[StepIn] = Field(..., min_length=1)
    env_id: int | None = Field(None, description="执行环境id；给了则取其 base_url/headers")
    base_url: str | None = Field(None, description="不传 env_id 时使用")
    headers: dict | None = Field(None, description="附加/覆盖请求头")
    task_type: TaskType = "snapshot"
    rel_id: int = Field(0, description="关联业务id（调试可传 0）")
    timeout: int = Field(30, ge=1, le=600)
    stop_on_fail: bool = True
    persist: bool = Field(True, description="是否写入 task_record")


class TaskListItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    task_type: str
    rel_id: int
    env_id: int | None = None
    status: str
    feishu_send_status: int
    start_time: datetime | None = None
    end_time: datetime | None = None


class TaskDetail(TaskListItem):
    run_log: str | None = None
    report: dict | None = None
    ai_analysis: str | None = None
