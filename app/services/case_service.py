"""测试用例执行服务：接口用例复用执行引擎 + 断言，落 task_record(task_type=case)。"""
from sqlalchemy.orm import Session

from app.db.models.case import TestCase
from app.db.models.task import TaskRecord
from app.services import task_service
from app.services.http_engine import StepSpec


def _case_to_spec(case: TestCase) -> StepSpec:
    return StepSpec(
        api_path=case.api_path,
        method=case.method or "GET",
        request_body=case.request_body,
        expect=case.expect_result,
        description=case.case_name,
    )


def execute_case(
    db: Session,
    case: TestCase,
    env_id: int | None = None,
    base_url: str | None = None,
    headers: dict | None = None,
    timeout: int = 30,
) -> TaskRecord:
    if case.case_type != "interface":
        raise ValueError("仅接口自动化用例可执行（功能测试用例不执行）")
    if not case.api_path:
        raise ValueError(f"接口用例缺少 api_path: id={case.id}")
    return task_service.execute_task(
        db,
        task_type="case",
        rel_id=case.id,
        specs=[_case_to_spec(case)],
        env_id=env_id,
        base_url=base_url,
        headers=headers,
        timeout=timeout,
    )


def batch_execute(
    db: Session,
    cases: list[TestCase],
    env_id: int | None = None,
    base_url: str | None = None,
    headers: dict | None = None,
    timeout: int = 30,
) -> dict:
    items: list[dict] = []
    success = failed = skipped = 0
    for case in cases:
        if case.case_type != "interface" or not case.api_path:
            skipped += 1
            items.append({
                "case_id": case.id,
                "case_name": case.case_name,
                "status": "跳过",
                "reason": "非接口用例或缺少 api_path",
            })
            continue
        try:
            record = execute_case(db, case, env_id=env_id, base_url=base_url, headers=headers, timeout=timeout)
        except ValueError as exc:
            skipped += 1
            items.append({"case_id": case.id, "case_name": case.case_name, "status": "跳过", "reason": str(exc)})
            continue
        if record.status == "成功":
            success += 1
        else:
            failed += 1
        items.append({
            "case_id": case.id,
            "case_name": case.case_name,
            "task_id": record.id,
            "status": record.status,
        })
    return {"total": len(cases), "success": success, "failed": failed, "skipped": skipped, "items": items}
