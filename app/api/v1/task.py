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


@router.delete("/tasks/{task_id}", summary="删除任务记录")
def delete_task(task_id: int, db: Session = Depends(get_db)):
    obj = crud.get(db, task_id)
    if not obj:
        raise HTTPException(status_code=404, detail=f"任务不存在: id={task_id}")
    crud.delete(db, obj)
    return ok(True, msg="删除成功")


def _report_kind(goal: str, session_id: str | None) -> str:
    g = goal or ""
    if "漏测分析" in g:
        return "漏测分析"
    if "按漏测清单执行自动测试" in g:
        return "自动测试结果"
    if session_id:
        return "对话"
    return "探索报告"


def _report_summary(text: str, n: int = 160) -> str:
    lines = [ln.strip(" #*-\t｜|") for ln in (text or "").replace("\r", " ").splitlines() if ln.strip()]
    joined = " ".join(lines)
    return joined[:n] + ("…" if len(joined) > n else "")


@router.get("/reports", summary="测试报告列表(AI 生成的报告)")
def list_reports(limit: int = Query(100, ge=1, le=500), db: Session = Depends(get_db)):
    rows = crud.list_all(db, task_type="agent", limit=limit)
    out = []
    for r in rows:
        rep = r.report or {}
        final = (r.ai_analysis or rep.get("final") or "").strip()
        if not final:
            continue
        out.append({
            "task_id": r.id,
            "kind": _report_kind(rep.get("goal") or "", r.session_id),
            "session_id": r.session_id,
            "status": r.status,
            "message": rep.get("message"),
            "create_time": r.start_time.isoformat() if r.start_time else None,
            "chars": len(final),
            "summary": _report_summary(final),
        })
    return ok(out)
