"""飞书文档巡检接口。"""
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.crud import feishu_record as crud
from app.db.session import get_db
from app.schemas.common import fail, ok
from app.schemas.feishu import FeishuCheckIn, FeishuConfirmIn, FeishuRecordItem
from app.services import feishu_service

router = APIRouter(tags=["feishu 飞书文档巡检"])


@router.post("/feishu/check", summary="触发巡检(拉文档→对比→识别变更→匹配受影响项)")
def run_check(payload: FeishuCheckIn, db: Session = Depends(get_db)):
    record = feishu_service.run_check(
        db, payload.business_code, payload.doc_url, payload.create_user, payload.mock_new_content
    )
    return ok(FeishuRecordItem.model_validate(record).model_dump(mode="json"))


@router.get("/feishu/records", summary="巡检记录列表")
def list_records(
    business_code: str | None = Query(None),
    check_status: str | None = Query(None, description="待处理/已确认更新/忽略"),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    db: Session = Depends(get_db),
):
    rows = crud.list_all(db, business_code=business_code, check_status=check_status, skip=skip, limit=limit)
    return ok([FeishuRecordItem.model_validate(r).model_dump(mode="json") for r in rows])


@router.get("/feishu/records/{record_id}", summary="巡检记录详情")
def get_record(record_id: int, db: Session = Depends(get_db)):
    obj = crud.get(db, record_id)
    if not obj:
        raise HTTPException(404, f"巡检记录不存在: id={record_id}")
    return ok(FeishuRecordItem.model_validate(obj).model_dump(mode="json"))


@router.post("/feishu/records/{record_id}/confirm", summary="按方案更新(整条/单条)后置为已确认更新")
def confirm(record_id: int, payload: FeishuConfirmIn, db: Session = Depends(get_db)):
    obj = crud.get(db, record_id)
    if not obj:
        raise HTTPException(404, f"巡检记录不存在: id={record_id}")
    if obj.check_status == "已确认更新":
        return fail("该记录已确认更新，请勿重复操作", code=400)
    if not obj.affected_api_list:
        return fail("本次无接口变更，无需更新", code=400)
    result = feishu_service.confirm(db, obj, mode=payload.mode, create_user=payload.create_user)
    return ok({"record_id": obj.id, "check_status": obj.check_status, "mode": payload.mode, **result})


@router.post("/feishu/records/{record_id}/ignore", summary="忽略本次变更")
def ignore(record_id: int, db: Session = Depends(get_db)):
    obj = crud.get(db, record_id)
    if not obj:
        raise HTTPException(404, f"巡检记录不存在: id={record_id}")
    obj = feishu_service.ignore(db, obj)
    return ok({"record_id": obj.id, "check_status": obj.check_status})
