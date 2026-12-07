"""测试用例库接口（接口自动化用例 + 功能测试用例）。"""
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.crud import case as crud
from app.db.session import get_db
from app.schemas.case import (
    CaseBatchExecuteIn,
    CaseBusinessExecuteIn,
    CaseCreate,
    CaseExecuteIn,
    CaseItem,
    CaseUpdate,
)
from app.schemas.common import fail, ok
from app.services import case_service

router = APIRouter(tags=["case 测试用例库"])


def _interface_error(case_type: str | None, api_path: str | None, method: str | None) -> str | None:
    if case_type == "interface" and (not api_path or not method):
        return "接口自动化用例必须提供 api_path 和 method"
    return None


@router.post("/cases", summary="新增用例")
def create_case(payload: CaseCreate, db: Session = Depends(get_db)):
    err = _interface_error(payload.case_type, payload.api_path, payload.method)
    if err:
        return fail(err, code=400)
    obj = crud.create(db, payload)
    return ok(CaseItem.model_validate(obj).model_dump(mode="json"))


@router.get("/cases", summary="用例列表(case_type/business_code/关键字筛选)")
def list_cases(
    business_code: str | None = Query(None),
    case_type: str | None = Query(None, description="interface/functional"),
    keyword: str | None = Query(None, description="用例名模糊"),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    db: Session = Depends(get_db),
):
    rows = crud.list_all(
        db, business_code=business_code, case_type=case_type, keyword=keyword, skip=skip, limit=limit
    )
    return ok([CaseItem.model_validate(r).model_dump(mode="json") for r in rows])


@router.get("/cases/{case_id}", summary="用例详情")
def get_case(case_id: int, db: Session = Depends(get_db)):
    obj = crud.get(db, case_id)
    if not obj:
        raise HTTPException(404, f"用例不存在: id={case_id}")
    return ok(CaseItem.model_validate(obj).model_dump(mode="json"))


@router.put("/cases/{case_id}", summary="更新用例")
def update_case(case_id: int, payload: CaseUpdate, db: Session = Depends(get_db)):
    obj = crud.get(db, case_id)
    if not obj:
        raise HTTPException(404, f"用例不存在: id={case_id}")
    ct = payload.case_type or obj.case_type
    api_path = payload.api_path if payload.api_path is not None else obj.api_path
    method = payload.method if payload.method is not None else obj.method
    err = _interface_error(ct, api_path, method)
    if err:
        return fail(err, code=400)
    obj = crud.update(db, obj, payload)
    return ok(CaseItem.model_validate(obj).model_dump(mode="json"))


@router.delete("/cases/{case_id}", summary="删除用例")
def delete_case(case_id: int, db: Session = Depends(get_db)):
    obj = crud.get(db, case_id)
    if not obj:
        raise HTTPException(404, f"用例不存在: id={case_id}")
    crud.delete(db, obj)
    return ok(True, msg="删除成功")


@router.post("/cases/{case_id}/execute", summary="执行单条接口用例")
def execute_case(case_id: int, payload: CaseExecuteIn, db: Session = Depends(get_db)):
    obj = crud.get(db, case_id)
    if not obj:
        raise HTTPException(404, f"用例不存在: id={case_id}")
    try:
        record = case_service.execute_case(
            db,
            obj,
            env_id=payload.env_id,
            base_url=payload.base_url,
            headers=payload.headers,
            timeout=payload.timeout,
        )
    except ValueError as exc:
        return fail(str(exc), code=400)
    return ok({
        "task_id": record.id,
        "status": record.status,
        "report": record.report,
        "run_log": record.run_log,
    })


@router.post("/cases/batch-execute", summary="批量执行接口用例")
def batch_execute(payload: CaseBatchExecuteIn, db: Session = Depends(get_db)):
    cases = crud.get_many(db, payload.case_ids)
    if not cases:
        return fail("未找到任何用例", code=400)
    summary = case_service.batch_execute(
        db,
        cases,
        env_id=payload.env_id,
        base_url=payload.base_url,
        headers=payload.headers,
        timeout=payload.timeout,
    )
    return ok(summary)


@router.post("/cases/business-execute", summary="按业务执行全部接口用例(业务级回归)")
def business_execute(payload: CaseBusinessExecuteIn, db: Session = Depends(get_db)):
    cases = crud.list_all(db, business_code=payload.business_code, case_type="interface", limit=500)
    cases = [c for c in cases if c.api_path]
    if not cases:
        return fail(f"该业务下没有可执行的接口用例: {payload.business_code}", code=400)
    summary = case_service.batch_execute(
        db,
        cases,
        env_id=payload.env_id,
        base_url=payload.base_url,
        headers=payload.headers,
        timeout=payload.timeout,
    )
    return ok({"business_code": payload.business_code, **summary})
