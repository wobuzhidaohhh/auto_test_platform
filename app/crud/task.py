"""task_record 任务记录数据访问。"""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models.task import TaskRecord


def get(db: Session, task_id: int) -> TaskRecord | None:
    return db.get(TaskRecord, task_id)


def list_all(
    db: Session,
    task_type: str | None = None,
    rel_id: int | None = None,
    status: str | None = None,
    skip: int = 0,
    limit: int = 100,
) -> list[TaskRecord]:
    stmt = select(TaskRecord).order_by(TaskRecord.id.desc())
    if task_type:
        stmt = stmt.where(TaskRecord.task_type == task_type)
    if rel_id is not None:
        stmt = stmt.where(TaskRecord.rel_id == rel_id)
    if status:
        stmt = stmt.where(TaskRecord.status == status)
    stmt = stmt.offset(skip).limit(limit)
    return list(db.scalars(stmt).all())


def delete_many(db: Session, task_ids: list[int]) -> int:
    """批量删除（自测清理用）。"""
    from sqlalchemy import delete

    if not task_ids:
        return 0
    result = db.execute(delete(TaskRecord).where(TaskRecord.id.in_(task_ids)))
    db.commit()
    return result.rowcount or 0
