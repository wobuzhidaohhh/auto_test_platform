"""任务执行器：写 task_record + 复用 http_engine 串行执行。

被快照 / 用例 / 脚本模块复用：调用 execute_task 即可获得一条完整任务记录。
"""
from datetime import datetime

from sqlalchemy.orm import Session

from app.crud import environment as env_crud
from app.db.models.task import TaskRecord
from app.services.http_engine import DEFAULT_TIMEOUT, ChainResult, StepSpec, run_chain


def prepare_context(
    db: Session,
    env_id: int | None,
    base_url: str | None,
    headers: dict | None,
    *,
    allow_empty: bool = False,
) -> tuple[str, dict]:
    """解析执行上下文：若给 env_id 则加载环境的 base_url 与公共 headers 并合并。

    allow_empty=True 时，允许 base_url 为空（节点自带 base_url 的跨域链路会用到）。
    """
    merged = dict(headers or {})
    if env_id:
        env = env_crud.get(db, env_id)
        if env is None:
            raise ValueError(f"环境不存在: id={env_id}")
        base_url = base_url or env.base_url
        merged = {**(env.headers or {}), **merged}
    if not base_url and not allow_empty:
        raise ValueError("缺少 base_url：请传 env_id 或 base_url")
    return base_url or "", merged


def execute_task(
    db: Session,
    task_type: str,
    rel_id: int,
    specs: list[StepSpec],
    env_id: int | None = None,
    base_url: str | None = None,
    headers: dict | None = None,
    timeout: int = DEFAULT_TIMEOUT,
    stop_on_fail: bool = True,
    allow_empty_base: bool = False,
) -> TaskRecord:
    """创建 task_record(执行中) -> 执行链路 -> 回写结果，返回 TaskRecord。"""
    record = TaskRecord(
        task_type=task_type,
        rel_id=rel_id,
        env_id=env_id,
        status="执行中",
        start_time=datetime.now(),
    )
    db.add(record)
    db.commit()
    db.refresh(record)

    try:
        ctx_base_url, ctx_headers = prepare_context(db, env_id, base_url, headers, allow_empty=allow_empty_base)
        result: ChainResult = run_chain(
            ctx_base_url,
            specs,
            default_headers=ctx_headers,
            timeout=timeout,
            stop_on_fail=stop_on_fail,
        )
        record.status = "成功" if result.success else "失败"
        record.run_log = result.run_log
        record.report = result.report
    except Exception as exc:  # noqa: BLE001
        record.status = "失败"
        record.run_log = f"执行异常: {exc}"
        record.report = {"success": False, "error": str(exc)}

    record.end_time = datetime.now()
    db.commit()
    db.refresh(record)
    return record


def record_result(
    db: Session,
    task_type: str,
    rel_id: int,
    env_id: int | None,
    success: bool,
    run_log: str,
    report: dict | None = None,
    start_time: datetime | None = None,
) -> TaskRecord:
    """把一次非引擎执行（如脚本运行）的结果写入 task_record。"""
    record = TaskRecord(
        task_type=task_type,
        rel_id=rel_id,
        env_id=env_id,
        status="执行中",
        start_time=start_time or datetime.now(),
    )
    db.add(record)
    db.commit()
    db.refresh(record)

    record.status = "成功" if success else "失败"
    record.run_log = run_log
    record.report = report or {"success": success}
    record.end_time = datetime.now()
    db.commit()
    db.refresh(record)
    return record
