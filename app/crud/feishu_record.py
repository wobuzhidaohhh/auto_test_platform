"""feishu_doc_check_record 数据访问。"""
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models.feishu_record import FeishuDocCheckRecord


def get(db: Session, record_id: int) -> FeishuDocCheckRecord | None:
    return db.get(FeishuDocCheckRecord, record_id)


def list_all(
    db: Session,
    business_code: str | None = None,
    check_status: str | None = None,
    skip: int = 0,
    limit: int = 100,
) -> list[FeishuDocCheckRecord]:
    stmt = select(FeishuDocCheckRecord).order_by(FeishuDocCheckRecord.id.desc())
    if business_code:
        stmt = stmt.where(FeishuDocCheckRecord.business_code == business_code)
    if check_status:
        stmt = stmt.where(FeishuDocCheckRecord.check_status == check_status)
    return list(db.scalars(stmt.offset(skip).limit(limit)).all())


def get_last(db: Session, business_code: str, doc_url: str) -> FeishuDocCheckRecord | None:
    """取该业务+文档地址最近一条巡检记录（用于提供 old_doc_content）。"""
    stmt = (
        select(FeishuDocCheckRecord)
        .where(FeishuDocCheckRecord.business_code == business_code, FeishuDocCheckRecord.doc_url == doc_url)
        .order_by(FeishuDocCheckRecord.id.desc())
        .limit(1)
    )
    return db.scalars(stmt).first()


def create(db: Session, **fields: Any) -> FeishuDocCheckRecord:
    obj = FeishuDocCheckRecord(**fields)
    db.add(obj)
    db.commit()
    db.refresh(obj)
    return obj


def update(db: Session, obj: FeishuDocCheckRecord, **fields: Any) -> FeishuDocCheckRecord:
    for key, value in fields.items():
        setattr(obj, key, value)
    db.commit()
    db.refresh(obj)
    return obj
