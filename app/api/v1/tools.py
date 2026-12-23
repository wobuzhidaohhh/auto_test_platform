# -*- coding: utf-8 -*-
"""工具集接口：清单（AI 可发现）+ 调用（统一信封）。

- GET  /api/v1/tools                 工具清单（含 input_schema / output_schema）
- GET  /api/v1/tools/{name}          单个工具定义
- POST /api/v1/tools/{name}/invoke   调用工具（body = 入参；默认落 task_record 留痕）
"""
from fastapi import APIRouter, Body, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.common import ok
from app.services import task_service
from app.services.tools import (  # noqa: F401  导入即注册全部工具
    knowledge_tools,
    marketing_chain_tools,
    marketing_read_tools,
    marketing_tools,
    marketing_write_tools,
    pfpt_flow_tools,
    pfpt_return_tools,
    pfpt_sales_tools,
    pfpt_tools,
)
from app.services.tools import registry
from app.services.tools.contract import ToolContext

router = APIRouter(tags=["tools 工具集"])


@router.get("/tools", summary="工具清单(AI 可发现)")
def list_tools(namespace: str | None = Query(None, description="按命名空间过滤，如 marketing")):
    metas = registry.list_manifests()
    if namespace:
        metas = [m for m in metas if m.get("namespace") == namespace]
    return ok(metas)


@router.get("/tools/{name}", summary="单个工具定义")
def get_tool(name: str):
    tool = registry.get(name)
    if not tool:
        raise HTTPException(status_code=404, detail=f"工具不存在: {name}")
    return ok(tool.manifest())


@router.post("/tools/{name}/invoke", summary="调用工具(返回统一信封)")
def invoke_tool(
    name: str,
    arguments: dict = Body(default={}, description="工具入参(JSON)"),
    persist: bool = Query(True, description="是否写入 task_record 做留痕"),
    db: Session = Depends(get_db),
):
    tool = registry.get(name)
    if not tool:
        raise HTTPException(status_code=404, detail=f"工具不存在: {name}")

    result = registry.invoke(name, arguments, ToolContext())
    envelope = result.to_dict()

    if persist:
        try:
            record = task_service.record_result(
                db,
                task_type="tool",
                rel_id=0,
                env_id=None,
                success=result.ok,
                run_log=result.run_log(),
                report={"tool": name, "arguments": arguments, "envelope": envelope},
            )
            envelope["task_id"] = record.id
        except Exception as exc:  # noqa: BLE001  留痕失败不影响工具结果返回
            envelope["persist_error"] = f"{type(exc).__name__}: {exc}"

    return ok(envelope)
