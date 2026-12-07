"""AI 生成服务：生成留痕 + 人工确认落库。

关键规则（demo.md）：AI 结果必须先人工确认，不能自动写快照表/用例表。
"""
from sqlalchemy.orm import Session

from app.crud import ai_record as record_crud
from app.crud import business as business_crud
from app.crud import case as case_crud
from app.db.models.ai_record import AiGenerationRecord
from app.schemas.case import CaseCreate
from app.schemas.snapshot import ChainCreate
from app.services import ai_client, snapshot_service


def generate(
    db: Session,
    business_code: str,
    prompt: str,
    project_url: str | None = None,
    create_user: str | None = None,
) -> AiGenerationRecord:
    """调用 AI（Mock）生成链路+用例，落一条【待确认】留痕。"""
    try:
        result = ai_client.generate_chain_and_cases(business_code, prompt, project_url)
    except Exception as exc:  # noqa: BLE001
        return record_crud.create(
            db, business_code, prompt, ai_client.MODEL_NAME, {"intent": "generate", "raw_text": str(exc)},
            status="失败", create_user=create_user, error_message=f"AI 调用失败: {exc}",
        )
    return record_crud.create(
        db, business_code, prompt, result.model_name, result.raw,
        status="待确认", create_user=create_user,
    )


def confirm(
    db: Session,
    record: AiGenerationRecord,
    save_chain: bool = True,
    save_cases: bool = True,
    create_user: str | None = None,
) -> dict:
    """人工确认后，把 AI 结果写入快照表 / 用例表，并把留痕置为【成功】。"""
    raw = record.ai_raw_output or {}
    if raw.get("intent") != "generate":
        raise ValueError("该记录不是【生成】类型，无法确认落库")

    user = create_user or record.create_user
    biz = raw.get("business") or {}
    business_crud.upsert(
        db,
        biz.get("business_code") or record.business_code,
        biz.get("business_name") or record.business_code,
        biz.get("description"),
        user,
    )
    saved_snapshot_id = None
    saved_case_ids: list[int] = []

    if save_chain and raw.get("chain"):
        chain = snapshot_service.create_chain(
            db, ChainCreate(business_code=record.business_code, create_user=user, **raw["chain"])
        )
        saved_snapshot_id = chain.id

    if save_cases and raw.get("cases"):
        for item in raw["cases"]:
            obj = case_crud.create(db, CaseCreate(business_code=record.business_code, **item))
            saved_case_ids.append(obj.id)

    record_crud.update(
        db,
        record,
        status="成功",
        snapshot_id=saved_snapshot_id,
        case_id=(saved_case_ids[0] if len(saved_case_ids) == 1 else None),
    )
    return {
        "record_id": record.id,
        "status": record.status,
        "saved_snapshot_id": saved_snapshot_id,
        "saved_case_ids": saved_case_ids,
    }


def reject(db: Session, record: AiGenerationRecord) -> AiGenerationRecord:
    """人工驳回。"""
    return record_crud.update(db, record, status="失败", error_message="人工驳回")
