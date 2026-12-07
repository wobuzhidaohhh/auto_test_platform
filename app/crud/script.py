"""script_info 数据访问。"""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models.script import ScriptInfo
from app.schemas.script import ScriptCreate, ScriptUpdate


def get(db: Session, script_id: int) -> ScriptInfo | None:
    return db.get(ScriptInfo, script_id)


def list_all(
    db: Session,
    script_type: str | None = None,
    keyword: str | None = None,
    skip: int = 0,
    limit: int = 100,
) -> list[ScriptInfo]:
    stmt = select(ScriptInfo).order_by(ScriptInfo.id.desc())
    if script_type:
        stmt = stmt.where(ScriptInfo.script_type == script_type)
    if keyword:
        stmt = stmt.where(ScriptInfo.script_name.like(f"%{keyword}%"))
    return list(db.scalars(stmt.offset(skip).limit(limit)).all())


def create(db: Session, payload: ScriptCreate) -> ScriptInfo:
    obj = ScriptInfo(**payload.model_dump())
    db.add(obj)
    db.commit()
    db.refresh(obj)
    return obj


def update(db: Session, obj: ScriptInfo, payload: ScriptUpdate) -> ScriptInfo:
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(obj, field, value)
    db.commit()
    db.refresh(obj)
    return obj


def delete(db: Session, obj: ScriptInfo) -> None:
    db.delete(obj)
    db.commit()
