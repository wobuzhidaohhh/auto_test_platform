"""business 业务接口（用例库按业务组织）。"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.crud import business as crud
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
