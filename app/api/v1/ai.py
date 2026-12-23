"""AI 统一入口接口（生成链路+用例 / 上传Word文档生成 / 巡检占位）。"""
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from sqlalchemy.orm import Session

from app.core.config import settings
from app.crud import ai_record as crud
from app.db.session import get_db
from app.schemas.ai import AiConfirmIn, AiGenerateIn, AiRecordItem
from app.schemas.common import fail, ok
from app.services import ai_service, docx_reader

router = APIRouter(tags=["ai AI统一入口"])

MAX_DOC_BYTES = 10 * 1024 * 1024  # 上传文档大小上限 10MB


@router.post("/ai/generate", summary="AI生成(链路+用例)预览，人工确认后才落库")
def ai_generate(payload: AiGenerateIn, db: Session = Depends(get_db)):
    record = ai_service.generate(
        db, payload.business_code, payload.prompt, payload.project_url, payload.create_user
    )
    return ok({
        "record_id": record.id,
        "status": record.status,
        "model_name": record.model_name,
        "intent": (record.ai_raw_output or {}).get("intent"),
        "preview": record.ai_raw_output,
    })


@router.post("/ai/generate-upload", summary="上传Word需求文档(.docx)生成(预览，人工确认后才落库)")
def ai_generate_upload(
    file: UploadFile = File(..., description="需求文档(.docx)"),
    business_code: str = Form(..., max_length=64),
    prompt: str = Form("", description="补充提示词(可选)"),
    project_url: str | None = Form(None),
    create_user: str | None = Form(None),
    db: Session = Depends(get_db),
):
    filename = file.filename or ""
    if not filename.lower().endswith(".docx"):
        return fail("仅支持 .docx 格式的 Word 文档（.doc 请先另存为 .docx 再上传）", code=400)
    # 注意：本端点是同步 def（FastAPI 会丢进线程池执行）；
    # 若写成 async def 再调用阻塞式 requests，会卡死整个事件循环，
    # 导致生成期间所有请求（含 /health）超时 → 前端误报「后端未连接」。
    data = file.file.read()
    if not data:
        return fail("上传文件为空", code=400)
    if len(data) > MAX_DOC_BYTES:
        return fail("文档超过 10MB 大小限制", code=400)
    try:
        doc_text = docx_reader.extract_docx_text(data, max_chars=settings.AI_DOC_MAX_CHARS)
    except Exception as exc:  # noqa: BLE001  损坏/非docx文件等解析异常统一转 400
        return fail(f"Word 文档解析失败: {exc}", code=400)
    if not doc_text.strip():
        return fail("文档未解析到任何文本内容", code=400)

    # 文档正文拼进提示词，复用现有「生成留痕 → 预览 → 人工确认落库」流程
    full_prompt = (prompt.strip() + "\n\n" if prompt.strip() else "") + (
        f"【需求文档：{filename}】\n{doc_text}"
    )
    record = ai_service.generate(
        db, business_code, full_prompt, project_url or None, create_user or None
    )
    # 图片/内嵌表格无法提取：文档里常见「点击图片可查看完整电子表格」占位文字，提醒用户补充
    doc_warning = None
    if "点击图片" in doc_text:
        doc_warning = ("文档中的表格/图片内容未被提取（出现『点击图片可查看完整电子表格』占位）。"
                       "建议把关键表格（字段清单、业务规则）复制成文字，粘贴到「自然语言指令」里重新生成。")
    return ok({
        "record_id": record.id,
        "status": record.status,
        "model_name": record.model_name,
        "intent": (record.ai_raw_output or {}).get("intent"),
        "preview": record.ai_raw_output,
        "doc_name": filename,
        "doc_chars": len(doc_text),
        "doc_warning": doc_warning,
    })


@router.get("/ai/records", summary="AI生成记录列表")
def list_records(
    business_code: str | None = Query(None),
    status: str | None = Query(None, description="待确认/成功/失败"),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    db: Session = Depends(get_db),
):
    rows = crud.list_all(db, business_code=business_code, status=status, skip=skip, limit=limit)
    return ok([AiRecordItem.model_validate(r).model_dump(mode="json") for r in rows])


@router.get("/ai/records/{record_id}", summary="AI生成记录详情")
def get_record(record_id: int, db: Session = Depends(get_db)):
    obj = crud.get(db, record_id)
    if not obj:
        raise HTTPException(404, f"AI记录不存在: id={record_id}")
    return ok(AiRecordItem.model_validate(obj).model_dump(mode="json"))


@router.delete("/ai/records/{record_id}", summary="删除AI生成记录")
def delete_record(record_id: int, db: Session = Depends(get_db)):
    obj = crud.get(db, record_id)
    if not obj:
        raise HTTPException(404, f"AI记录不存在: id={record_id}")
    crud.delete(db, obj)
    return ok(True, msg="删除成功")


@router.post("/ai/generate/confirm", summary="人工确认后落库(快照/用例)")
def ai_confirm(payload: AiConfirmIn, db: Session = Depends(get_db)):
    record = crud.get(db, payload.record_id)
    if not record:
        raise HTTPException(404, f"AI记录不存在: id={payload.record_id}")
    if record.status == "成功":
        return fail("该记录已确认落库，请勿重复操作", code=400)
    try:
        result = ai_service.confirm(
            db, record, save_chain=payload.save_chain, save_cases=payload.save_cases,
            create_user=payload.create_user,
        )
    except ValueError as exc:
        return fail(str(exc), code=400)
    return ok(result)


@router.post("/ai/records/{record_id}/reject", summary="驳回AI结果")
def ai_reject(record_id: int, db: Session = Depends(get_db)):
    obj = crud.get(db, record_id)
    if not obj:
        raise HTTPException(404, f"AI记录不存在: id={record_id}")
    obj = ai_service.reject(db, obj)
    return ok({"record_id": obj.id, "status": obj.status})
