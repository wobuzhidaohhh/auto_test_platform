"""Agent Loop（自主探索）模块 Pydantic 模型。"""
from pydantic import BaseModel, Field


class AgentRunIn(BaseModel):
    goal: str = Field(..., max_length=2000, description="测试目标（自然语言，如：帮我测试一下我批发之后库存的变化）")
    max_steps: int = Field(8, ge=1, le=30, description="最大探索步数")
    allow_write: bool = Field(False, description="是否允许调用写/链路类工具（会真实造数）")
    namespaces: list[str] | None = Field(None, description="限定工具命名空间（如 [\"pfpt\",\"pm\"]），不传=全部")
    env_id: int | None = Field(None, description="执行环境id（可选）")
    create_user: str | None = Field(None, max_length=50)


class GapAnalysisIn(BaseModel):
    business: str = Field("批发批退(pfpt)", max_length=200, description="要分析的业务/项目（默认批发批退）")
    focus: str | None = Field(None, max_length=500, description="可选：重点关注，如「寄样与库存联动」")
    max_steps: int = Field(10, ge=1, le=30)
    namespaces: list[str] | None = Field(None, description="工具命名空间，默认 [\"pfpt\",\"pm\"]")
    env_id: int | None = None
    create_user: str | None = Field(None, max_length=50)


class GapTestIn(BaseModel):
    source_task_id: int = Field(..., description="漏测分析任务的 task_id（取其报告作为清单）")
    max_steps: int = Field(15, ge=1, le=30, description="自动测试最大步数")
    namespaces: list[str] | None = Field(None, description="工具命名空间，默认 [\"pfpt\"]")
    env_id: int | None = None
    create_user: str | None = Field(None, max_length=50)


class ChatIn(BaseModel):
    session_id: str | None = Field(None, max_length=64, description="会话id；不传=新建会话")
    message: str = Field(..., max_length=2000, description="本轮用户消息")
    max_steps: int = Field(8, ge=1, le=30)
    allow_write: bool = Field(False, description="是否允许写/链路工具（会真实造数）")
    namespaces: list[str] | None = Field(None, description="工具命名空间，默认 [\"pfpt\",\"pm\"]")
    create_user: str | None = Field(None, max_length=50)
