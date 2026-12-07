"""HTTP 执行引擎接口（调试 / 临时链路执行）。

后续快照模块会把链路的节点转成 steps 复用同一引擎，并把结果落到 task_record。
"""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.common import fail, ok
from app.schemas.task import EngineRunIn
from app.services import task_service
from app.services.http_engine import StepSpec, run_chain

router = APIRouter(tags=["engine HTTP执行引擎"])


def to_specs(payload: EngineRunIn) -> list[StepSpec]:
    return [
        StepSpec(
            api_path=s.api_path,
            method=s.method,
            request_body=s.request_body,
            headers=s.headers,
            param_map=s.param_map,
            description=s.description,
        )
        for s in payload.steps
    ]


@router.post("/engine/run", summary="执行链路(可落库为任务)")
def run_engine(payload: EngineRunIn, db: Session = Depends(get_db)):
    specs = to_specs(payload)
    try:
        if payload.persist:
            record = task_service.execute_task(
                db,
                task_type=payload.task_type,
                rel_id=payload.rel_id,
                specs=specs,
                env_id=payload.env_id,
                base_url=payload.base_url,
                headers=payload.headers,
                timeout=payload.timeout,
                stop_on_fail=payload.stop_on_fail,
            )
            return ok({
                "task_id": record.id,
                "status": record.status,
                "report": record.report,
                "run_log": record.run_log,
            })
        base_url, headers = task_service.prepare_context(db, payload.env_id, payload.base_url, payload.headers)
        result = run_chain(
            base_url, specs, default_headers=headers, timeout=payload.timeout, stop_on_fail=payload.stop_on_fail
        )
        return ok({
            "task_id": None,
            "status": "成功" if result.success else "失败",
            "report": result.report,
            "run_log": result.run_log,
        })
    except ValueError as exc:
        return fail(str(exc), code=400)
