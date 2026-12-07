"""test_case 测试用例数据访问。"""
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.db.models.case import TestCase
from app.schemas.case import CaseCreate, CaseUpdate


def get(db: Session, case_id: int) -> TestCase | None:
    return db.get(TestCase, case_id)


def list_all(
    db: Session,
    business_code: str | None = None,
    case_type: str | None = None,
    keyword: str | None = None,
    skip: int = 0,
    limit: int = 100,
) -> list[TestCase]:
    stmt = select(TestCase).order_by(TestCase.id.desc())
    if business_code:
        stmt = stmt.where(TestCase.business_code == business_code)
    if case_type:
        stmt = stmt.where(TestCase.case_type == case_type)
    if keyword:
        stmt = stmt.where(TestCase.case_name.like(f"%{keyword}%"))
    return list(db.scalars(stmt.offset(skip).limit(limit)).all())


def get_many(db: Session, case_ids: list[int]) -> list[TestCase]:
    if not case_ids:
        return []
    return list(db.scalars(select(TestCase).where(TestCase.id.in_(case_ids))).all())


def create(db: Session, payload: CaseCreate) -> TestCase:
    obj = TestCase(**payload.model_dump())
    db.add(obj)
    db.commit()
    db.refresh(obj)
    return obj


def update(db: Session, obj: TestCase, payload: CaseUpdate) -> TestCase:
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(obj, field, value)
    db.commit()
    db.refresh(obj)
    return obj


def delete(db: Session, obj: TestCase) -> None:
    db.delete(obj)
    db.commit()


def delete_many(db: Session, case_ids: list[int]) -> int:
    if not case_ids:
        return 0
    result = db.execute(delete(TestCase).where(TestCase.id.in_(case_ids)))
    db.commit()
    return result.rowcount or 0
