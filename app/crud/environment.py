"""environment 环境表数据访问。"""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models.environment import Environment
from app.schemas.environment import EnvironmentCreate, EnvironmentUpdate


def get(db: Session, env_id: int) -> Environment | None:
    return db.get(Environment, env_id)


def get_by_name(db: Session, env_name: str) -> Environment | None:
    return db.scalar(select(Environment).where(Environment.env_name == env_name))


def list_all(
    db: Session,
    env_name: str | None = None,
    skip: int = 0,
    limit: int = 100,
) -> list[Environment]:
    stmt = select(Environment).order_by(Environment.id.desc())
    if env_name:
        stmt = stmt.where(Environment.env_name.like(f"%{env_name}%"))
    stmt = stmt.offset(skip).limit(limit)
    return list(db.scalars(stmt).all())


def create(db: Session, payload: EnvironmentCreate) -> Environment:
    obj = Environment(**payload.model_dump())
    db.add(obj)
    db.commit()
    db.refresh(obj)
    return obj


def update(db: Session, obj: Environment, payload: EnvironmentUpdate) -> Environment:
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(obj, field, value)
    db.commit()
    db.refresh(obj)
    return obj


def delete(db: Session, obj: Environment) -> None:
    db.delete(obj)
    db.commit()
