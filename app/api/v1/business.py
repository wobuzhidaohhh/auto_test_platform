"""business 业务接口（用例库按业务组织）。"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.crud import business as crud
from app.crud import case as case_crud
from app.crud import snapshot as snap_crud
from app.db.session import get_db
from app.schemas.business import BusinessCreate, BusinessItem, BusinessOverviewItem, BusinessUpdate
from app.schemas.common import fail, ok

router = APIRouter(tags=["business 业务"])


@router.get("/businesses", summary="业务列表(含功能/接口用例数、版本数)")
def list_businesses(db: Session = Depends(get_db)):
    return ok([BusinessOverviewItem(**x).model_dump(mode="json") for x in crud.overview(db)])


@router.post("/businesses", summary="新增业务")
def create_business(payload: BusinessCreate, db: Session = Depends(get_db)):
    if crud.get_by_code(db, payload.business_code):
        return fail(f"业务编码已存在: {payload.business_code}", code=400)
    obj = crud.create(db, payload)
    return ok(BusinessItem.model_validate(obj).model_dump(mode="json"))


@router.get("/businesses/{business_code}", summary="业务详情")
def get_business(business_code: str, db: Session = Depends(get_db)):
    obj = crud.get_by_code(db, business_code)
    if not obj:
        raise HTTPException(404, f"业务不存在: {business_code}")
    return ok(BusinessItem.model_validate(obj).model_dump(mode="json"))


@router.put("/businesses/{business_code}", summary="更新业务")
def update_business(business_code: str, payload: BusinessUpdate, db: Session = Depends(get_db)):
    obj = crud.get_by_code(db, business_code)
    if not obj:
        raise HTTPException(404, f"业务不存在: {business_code}")
    obj = crud.update(db, obj, payload)
    return ok(BusinessItem.model_validate(obj).model_dump(mode="json"))


@router.delete("/businesses/{business_code}", summary="删除业务")
def delete_business(business_code: str, db: Session = Depends(get_db)):
    obj = crud.get_by_code(db, business_code)
    if not obj:
        raise HTTPException(404, f"业务不存在: {business_code}")
    crud.delete(db, obj)
    return ok(True, msg="删除成功")


@router.delete("/businesses/{business_code}/purge", summary="删除业务并级联清理其用例/快照链路")
def purge_business(business_code: str, db: Session = Depends(get_db)):
    """一键清理：删除该业务下所有用例、所有版本的快照链路（含节点），以及业务本身。"""
    removed_cases = 0
    for case in case_crud.list_all(db, business_code=business_code, limit=100000):
        case_crud.delete(db, case)
        removed_cases += 1
    removed_chains = 0
    for chain in list(snap_crud.list_versions(db, business_code)):
        snap_crud.delete_chain(db, chain)
        removed_chains += 1
    biz = crud.get_by_code(db, business_code)
    if biz:
        crud.delete(db, biz)
    return ok({"business_code": business_code, "deleted_cases": removed_cases,
               "deleted_chains": removed_chains}, msg="清理完成")
