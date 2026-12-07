"""business 业务数据访问。"""
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models.business import Business
from app.db.models.case import TestCase
from app.db.models.snapshot import SnapshotChain
from app.schemas.business import BusinessCreate, BusinessUpdate


def get(db: Session, business_id: int) -> Business | None:
    return db.get(Business, business_id)


def get_by_code(db: Session, business_code: str) -> Business | None:
    return db.scalar(select(Business).where(Business.business_code == business_code))


def list_all(db: Session, skip: int = 0, limit: int = 100) -> list[Business]:
    stmt = select(Business).order_by(Business.id.desc()).offset(skip).limit(limit)
    return list(db.scalars(stmt).all())


def create(db: Session, payload: BusinessCreate) -> Business:
    obj = Business(**payload.model_dump())
    db.add(obj)
    db.commit()
    db.refresh(obj)
    return obj


def update(db: Session, obj: Business, payload: BusinessUpdate) -> Business:
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(obj, field, value)
    db.commit()
    db.refresh(obj)
    return obj


def delete(db: Session, obj: Business) -> None:
    db.delete(obj)
    db.commit()


def upsert(
    db: Session,
    business_code: str,
    business_name: str,
    description: str | None = None,
    create_user: str | None = None,
) -> Business:
    """存在则更新名称/描述，否则新建。"""
    obj = get_by_code(db, business_code)
    if obj is None:
        return create(db, BusinessCreate(
            business_code=business_code, business_name=business_name,
            description=description, create_user=create_user,
        ))
    if business_name:
        obj.business_name = business_name
    if description is not None:
        obj.description = description
    db.commit()
    db.refresh(obj)
    return obj


def overview(db: Session) -> list[dict]:
    """业务总览：业务表 ∪ 用例表 ∪ 快照表 中出现的业务编码，并统计各类数量。"""
    codes: set[str] = set()
    codes.update(db.scalars(select(Business.business_code)).all())
    codes.update(db.scalars(select(TestCase.business_code).distinct()).all())
    codes.update(db.scalars(select(SnapshotChain.business_code).distinct()).all())

    items: list[dict] = []
    for code in sorted(codes):
        obj = get_by_code(db, code)
        func_n = db.scalar(
            select(func.count()).select_from(TestCase)
            .where(TestCase.business_code == code, TestCase.case_type == "functional")
        ) or 0
        int_n = db.scalar(
            select(func.count()).select_from(TestCase)
            .where(TestCase.business_code == code, TestCase.case_type == "interface")
        ) or 0
        versions = db.scalar(
            select(func.count()).select_from(SnapshotChain).where(SnapshotChain.business_code == code)
        ) or 0
        latest = db.scalars(
            select(SnapshotChain).where(SnapshotChain.business_code == code)
            .order_by(SnapshotChain.id.desc()).limit(1)
        ).first()
        items.append({
            "business_code": code,
            "business_name": obj.business_name if obj else code,
            "description": obj.description if obj else None,
            "functional_count": func_n,
            "interface_count": int_n,
            "snapshot_versions": versions,
            "latest_version": latest.version if latest else None,
            "latest_chain_name": latest.chain_name if latest else None,
        })
    return items
