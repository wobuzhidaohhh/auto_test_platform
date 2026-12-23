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
    session_id: str | None = None,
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
    if session_id:
        stmt = stmt.where(TaskRecord.session_id == session_id)
    stmt = stmt.offset(skip).limit(limit)
    return list(db.scalars(stmt).all())


def list_turns(db: Session, session_id: str) -> list[TaskRecord]:
    """某会话的所有轮次（按时间升序）。"""
    stmt = (select(TaskRecord)
            .where(TaskRecord.session_id == session_id)
            .order_by(TaskRecord.id.asc()))
    return list(db.scalars(stmt).all())


def list_sessions(db: Session, limit: int = 200) -> list[dict]:
    """会话列表（对话式任务，按最近活跃倒序）。"""
    rows = list(db.scalars(
        select(TaskRecord).where(TaskRecord.session_id.isnot(None))
        .order_by(TaskRecord.id.desc()).limit(limit * 20)
    ).all())
    sessions: dict[str, dict] = {}
    for r in rows:
        sid = r.session_id
        item = sessions.setdefault(sid, {"session_id": sid, "turns": 0, "last_id": r.id,
                                         "create_time": r.start_time})
        item["turns"] += 1
        item["last_id"] = max(item["last_id"], r.id)
    return sorted(sessions.values(), key=lambda x: x["last_id"], reverse=True)[:limit]


def delete_many(db: Session, task_ids: list[int]) -> int:
    """批量删除（自测清理用）。"""
    from sqlalchemy import delete

    if not task_ids:
        return 0
    result = db.execute(delete(TaskRecord).where(TaskRecord.id.in_(task_ids)))
    db.commit()
    return result.rowcount or 0


def delete(db: Session, obj: TaskRecord) -> None:
    db.delete(obj)
    db.commit()
