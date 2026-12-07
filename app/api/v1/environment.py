"""environment 环境模块接口（环境隔离：base_url + 公共 headers/token）。"""
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.crud import environment as crud
from app.db.session import get_db
from app.schemas.common import fail, ok
from app.schemas.environment import (
    EnvironmentCreate,
    EnvironmentDetail,
    EnvironmentListItem,
    EnvironmentUpdate,
)

router = APIRouter(tags=["environment 环境管理"])


@router.post("/environments", summary="新增环境")
def create_environment(payload: EnvironmentCreate, db: Session = Depends(get_db)):
    if crud.get_by_name(db, payload.env_name):
        return fail(f"环境名称已存在: {payload.env_name}", code=400)
    obj = crud.create(db, payload)
    return ok(EnvironmentDetail.model_validate(obj).model_dump(mode="json"))


@router.get("/environments", summary="环境列表(不含 headers)")
def list_environments(
    env_name: str | None = Query(None, description="按环境名模糊筛选"),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    db: Session = Depends(get_db),
):
    rows = crud.list_all(db, env_name=env_name, skip=skip, limit=limit)
    data = [EnvironmentListItem.model_validate(r).model_dump(mode="json") for r in rows]
    return ok(data)


@router.get("/environments/{env_id}", summary="环境详情(含 headers)")
def get_environment(env_id: int, db: Session = Depends(get_db)):
    obj = crud.get(db, env_id)
    if not obj:
        raise HTTPException(status_code=404, detail=f"环境不存在: id={env_id}")
    return ok(EnvironmentDetail.model_validate(obj).model_dump(mode="json"))


@router.put("/environments/{env_id}", summary="更新环境")
def update_environment(env_id: int, payload: EnvironmentUpdate, db: Session = Depends(get_db)):
    obj = crud.get(db, env_id)
    if not obj:
        raise HTTPException(status_code=404, detail=f"环境不存在: id={env_id}")
    if payload.env_name and payload.env_name != obj.env_name and crud.get_by_name(db, payload.env_name):
        return fail(f"环境名称已存在: {payload.env_name}", code=400)
    obj = crud.update(db, obj, payload)
    return ok(EnvironmentDetail.model_validate(obj).model_dump(mode="json"))


@router.delete("/environments/{env_id}", summary="删除环境")
def delete_environment(env_id: int, db: Session = Depends(get_db)):
    obj = crud.get(db, env_id)
    if not obj:
        raise HTTPException(status_code=404, detail=f"环境不存在: id={env_id}")
    crud.delete(db, obj)
    return ok(True, msg="删除成功")
