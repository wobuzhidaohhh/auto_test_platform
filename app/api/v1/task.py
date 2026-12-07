"""task_record 任务记录接口（任务中心：查看日志与报告）。"""
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.crud import task as crud
from app.db.session import get_db
from app.schemas.common import ok
from app.schemas.task import TaskDetail, TaskListItem

router = APIRouter(tags=["task 任务记录"])


@router.get("/tasks", summary="任务列表")
def list_tasks(
    task_type: str | None = Query(None, description="snapshot/case/script_interface/script_ui"),
    rel_id: int | None = Query(None, description="关联业务id"),
    status: str | None = Query(None, description="待确认/执行中/成功/失败"),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    db: Session = Depends(get_db),
):
    rows = crud.list_all(db, task_type=task_type, rel_id=rel_id, status=status, skip=skip, limit=limit)
    return ok([TaskListItem.model_validate(r).model_dump(mode="json") for r in rows])


@router.get("/tasks/{task_id}", summary="任务详情(含 run_log/report/ai_analysis)")
def get_task(task_id: int, db: Session = Depends(get_db)):
    obj = crud.get(db, task_id)
    if not obj:
        raise HTTPException(status_code=404, detail=f"任务不存在: id={task_id}")
    return ok(TaskDetail.model_validate(obj).model_dump(mode="json"))
