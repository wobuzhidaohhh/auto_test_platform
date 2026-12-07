"""script_info 回归脚本相关 Pydantic 模型。"""
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

ScriptType = Literal["interface", "ui"]
ScriptSource = Literal["text", "path", "git"]


class ScriptCreate(BaseModel):
    script_name: str = Field(..., max_length=200)
    script_type: ScriptType
    script_content: str = Field("", description="脚本内容（source=text 时必填）")
    script_source: ScriptSource = Field("text", description="text单文件代码 / path本地目录 / git仓库")
    work_dir: str | None = Field(None, max_length=500, description="path=项目目录；git=仓库地址(可用#分支)")
    run_command: str | None = Field(None, max_length=500, description="入口命令，如 python -m xxx.main")
    setup_command: str | None = Field(None, max_length=500, description="执行前命令(可选)")
    env_vars: dict | None = Field(None, description="额外环境变量(JSON)，注入脚本进程")
    report_glob: str | None = Field(None, max_length=200, description="执行后收集的产物(glob)")
    cron_expr: str | None = Field(None, max_length=50, description="定时表达式(二期)")
    remark: str | None = Field(None, max_length=500)


class ScriptUpdate(BaseModel):
    script_name: str | None = Field(None, max_length=200)
    script_type: ScriptType | None = None
    script_content: str | None = None
    script_source: ScriptSource | None = None
    work_dir: str | None = None
    run_command: str | None = None
    setup_command: str | None = None
    env_vars: dict | None = None
    report_glob: str | None = None
    cron_expr: str | None = None
    remark: str | None = None


class ScriptListItem(BaseModel):
    """列表项：不含 script_content（可能较大）。"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    script_name: str
    script_type: str
    script_source: str = "text"
    work_dir: str | None = None
    run_command: str | None = None
    setup_command: str | None = None
    env_vars: dict | None = None
    report_glob: str | None = None
    cron_expr: str | None = None
    remark: str | None = None
    create_time: datetime | None = None


class ScriptDetail(ScriptListItem):
    script_content: str


class ScriptExecuteIn(BaseModel):
    env_id: int | None = Field(None, description="可选执行环境（其 base_url/headers 注入脚本环境变量）")
    base_url: str | None = Field(None, description="可选：覆盖 base_url（脚本内 TEST_BASE_URL）")
    headers: dict | None = Field(None, description="可选：追加/覆盖 headers（脚本内 TEST_HEADERS）")
    timeout: int | None = Field(None, ge=1, le=3600, description="执行超时秒数，默认取配置 SCRIPT_TIMEOUT")
