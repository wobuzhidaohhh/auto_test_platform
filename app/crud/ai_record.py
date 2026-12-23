"""ai_generation_record AI 生成留痕数据访问。"""
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models.ai_record import AiGenerationRecord


def get(db: Session, record_id: int) -> AiGenerationRecord | None:
    return db.get(AiGenerationRecord, record_id)


def list_all(
    db: Session,
    business_code: str | None = None,
    status: str | None = None,
    skip: int = 0,
    limit: int = 100,
) -> list[AiGenerationRecord]:
    stmt = select(AiGenerationRecord).order_by(AiGenerationRecord.id.desc())
    if business_code:
        stmt = stmt.where(AiGenerationRecord.business_code == business_code)
    if status:
        stmt = stmt.where(AiGenerationRecord.status == status)
    return list(db.scalars(stmt.offset(skip).limit(limit)).all())


def create(
    db: Session,
    business_code: str,
    prompt: str | None,
    model_name: str | None,
    raw: dict[str, Any] | None,
    status: str,
    create_user: str | None = None,
    error_message: str | None = None,
) -> AiGenerationRecord:
    obj = AiGenerationRecord(
        business_code=business_code,
        prompt=prompt,
        model_name=model_name,
        ai_raw_output=raw,
        status=status,
        create_user=create_user,
        error_message=error_message,
    )
    db.add(obj)
    db.commit()
    db.refresh(obj)
    return obj


def update(db: Session, obj: AiGenerationRecord, **fields) -> AiGenerationRecord:
    for key, value in fields.items():
        setattr(obj, key, value)
    db.commit()
    db.refresh(obj)
    return obj


def delete(db: Session, obj: AiGenerationRecord) -> None:
    db.delete(obj)
    db.commit()
