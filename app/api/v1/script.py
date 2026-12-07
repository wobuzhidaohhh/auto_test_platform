"""回归脚本接口（接口 / UI 脚本登记、查询、手动执行）。"""
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.crud import script as crud
from app.db.session import get_db
from app.schemas.common import fail, ok
from app.schemas.script import (
    ScriptCreate,
    ScriptDetail,
    ScriptExecuteIn,
    ScriptListItem,
    ScriptUpdate,
)
from app.services import script_service

router = APIRouter(tags=["script 回归脚本"])


@router.post("/scripts", summary="新增脚本(interface/ui)")
def create_script(payload: ScriptCreate, db: Session = Depends(get_db)):
    obj = crud.create(db, payload)
    return ok(ScriptDetail.model_validate(obj).model_dump(mode="json"))


@router.get("/scripts", summary="脚本列表(不含内容)")
def list_scripts(
    script_type: str | None = Query(None, description="interface/ui"),
    keyword: str | None = Query(None, description="脚本名模糊"),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    db: Session = Depends(get_db),
):
    rows = crud.list_all(db, script_type=script_type, keyword=keyword, skip=skip, limit=limit)
    return ok([ScriptListItem.model_validate(r).model_dump(mode="json") for r in rows])


@router.get("/scripts/{script_id}", summary="脚本详情(含内容)")
def get_script(script_id: int, db: Session = Depends(get_db)):
    obj = crud.get(db, script_id)
    if not obj:
        raise HTTPException(404, f"脚本不存在: id={script_id}")
    return ok(ScriptDetail.model_validate(obj).model_dump(mode="json"))


@router.put("/scripts/{script_id}", summary="更新脚本")
def update_script(script_id: int, payload: ScriptUpdate, db: Session = Depends(get_db)):
    obj = crud.get(db, script_id)
    if not obj:
        raise HTTPException(404, f"脚本不存在: id={script_id}")
    obj = crud.update(db, obj, payload)
    return ok(ScriptDetail.model_validate(obj).model_dump(mode="json"))


@router.delete("/scripts/{script_id}", summary="删除脚本")
def delete_script(script_id: int, db: Session = Depends(get_db)):
    obj = crud.get(db, script_id)
    if not obj:
        raise HTTPException(404, f"脚本不存在: id={script_id}")
    crud.delete(db, obj)
    return ok(True, msg="删除成功")


@router.post("/scripts/{script_id}/execute", summary="手动执行脚本（真实子进程执行）")
def execute_script(script_id: int, payload: ScriptExecuteIn, db: Session = Depends(get_db)):
    obj = crud.get(db, script_id)
    if not obj:
        raise HTTPException(404, f"脚本不存在: id={script_id}")
    try:
        record = script_service.execute_script(
            db, obj, env_id=payload.env_id, base_url=payload.base_url,
            headers=payload.headers, timeout=payload.timeout,
        )
    except ValueError as exc:
        return fail(str(exc), code=400)
    return ok({
        "task_id": record.id,
        "task_type": record.task_type,
        "status": record.status,
        "report": record.report,
        "run_log": record.run_log,
    })
