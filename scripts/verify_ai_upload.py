"""Step 11 自测：上传 Word(.docx) 需求文档 → AI 生成 → 留痕含文档文本 → 人工确认落库。

运行： python scripts/verify_ai_upload.py
"""
import io
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from docx import Document  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.core.config import settings  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402
from app.main import app  # noqa: E402
from app.services.docx_reader import extract_docx_text  # noqa: E402

BUSINESS = "BC-AI-UPLOAD"
DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def _cleanup(db):
    db.execute(text("DELETE FROM snapshot_node WHERE chain_id IN (SELECT id FROM snapshot_chain WHERE business_code=:b)"), {"b": BUSINESS})
    db.execute(text("DELETE FROM snapshot_chain WHERE business_code=:b"), {"b": BUSINESS})
    db.execute(text("DELETE FROM test_case WHERE business_code=:b"), {"b": BUSINESS})
    db.execute(text("DELETE FROM business WHERE business_code=:b"), {"b": BUSINESS})
    db.execute(text("DELETE FROM ai_generation_record WHERE business_code=:b"), {"b": BUSINESS})
    db.commit()


def _make_docx() -> bytes:
    """构造一份带正文段落 + 表格的需求文档。"""
    doc = Document()
    doc.add_paragraph("地址翻译业务需求说明")
    doc.add_paragraph("本业务提供地址翻译接口 POST /api/address/translate，重点测试渠道字段。")
    table = doc.add_table(rows=2, cols=2)
    table.rows[0].cells[0].text = "字段"
    table.rows[0].cells[1].text = "说明"
    table.rows[1].cells[0].text = "channel"
    table.rows[1].cells[1].text = "渠道编码"
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def main() -> int:
    settings.AI_MODE = "mock"  # 自测固定走本地 Mock，避免真实调用 Agent
    errors: list[str] = []
    client = TestClient(app)
    with SessionLocal() as db:
        _cleanup(db)

    doc_bytes = _make_docx()

    # 0) 解析器单测：段落 + 表格都在，且表格转成 Markdown
    doc_text = extract_docx_text(doc_bytes)
    print(f"[0] 解析文本 {len(doc_text)} 字：段落={'地址翻译业务需求说明' in doc_text} 表格={'| channel | 渠道编码 |' in doc_text}")
    if "地址翻译业务需求说明" not in doc_text or "| channel | 渠道编码 |" not in doc_text:
        errors.append("docx 解析缺少段落或表格内容")
    if "|---|---|" not in doc_text:
        errors.append("表格未转成 Markdown（缺表头分隔行）")

    # 1) 上传生成（预览，不落业务表）
    r = client.post("/api/v1/ai/generate-upload", data={
        "business_code": BUSINESS, "prompt": "根据需求文档生成用例", "create_user": "tester",
    }, files={"file": ("需求文档.docx", doc_bytes, DOCX_MIME)}).json()
    d = r.get("data") or {}
    print(f"[1] 上传生成 code={r.get('code')} record_id={d.get('record_id')} status={d.get('status')} "
          f"doc_name={d.get('doc_name')} doc_chars={d.get('doc_chars')}")
    if r.get("code") != 200 or d.get("status") != "待确认":
        errors.append("上传生成未成功进入待确认")
    rec_id = d.get("record_id")

    # 2) 留痕 prompt 含文档文本（含表格内容）；Mock 按文档里的「渠道」识别被测字段
    det = client.get(f"/api/v1/ai/records/{rec_id}").json()["data"]
    prompt = det.get("prompt") or ""
    tested = (d.get("preview") or {}).get("tested_fields")
    print(f"[2] 留痕含文档={'需求文档.docx' in prompt and '渠道编码' in prompt} tested_fields={tested}")
    if "需求文档.docx" not in prompt or "渠道编码" not in prompt:
        errors.append("留痕 prompt 未包含文档文本")
    if tested != ["channel"]:
        errors.append(f"文档内容未驱动被测字段识别: {tested}")
    # 确认前不应落业务表
    if client.get("/api/v1/cases", params={"business_code": BUSINESS}).json()["data"]:
        errors.append("确认前不应写入用例表")

    # 3) 人工确认落库（复用现有流程）
    c = client.post("/api/v1/ai/generate/confirm", json={
        "record_id": rec_id, "save_chain": True, "save_cases": True,
    }).json()["data"]
    print(f"[3] 确认落库 status={c['status']} snapshot_id={c['saved_snapshot_id']} 用例={len(c['saved_case_ids'])} 条")
    if c["status"] != "成功" or not c["saved_snapshot_id"] or not c["saved_case_ids"]:
        errors.append("上传生成的记录确认落库失败")

    # 4) 非法格式 .txt -> 400
    r4 = client.post("/api/v1/ai/generate-upload", data={"business_code": BUSINESS},
                     files={"file": ("a.txt", b"hello", "text/plain")}).json()
    print(f"[4] 非docx格式 -> code={r4.get('code')} msg={r4.get('msg')}")
    if r4.get("code") != 400:
        errors.append("非 .docx 格式应返回 400")

    # 5) 损坏的 docx（假字节）-> 400
    r5 = client.post("/api/v1/ai/generate-upload", data={"business_code": BUSINESS},
                     files={"file": ("bad.docx", b"not-a-zip", DOCX_MIME)}).json()
    print(f"[5] 损坏docx -> code={r5.get('code')}")
    if r5.get("code") != 400:
        errors.append("损坏 docx 应返回 400")

    # 6) 空文档（无文本）-> 400
    empty = Document()
    buf = io.BytesIO()
    empty.save(buf)
    r6 = client.post("/api/v1/ai/generate-upload", data={"business_code": BUSINESS},
                     files={"file": ("empty.docx", buf.getvalue(), DOCX_MIME)}).json()
    print(f"[6] 空文档 -> code={r6.get('code')}")
    if r6.get("code") != 400:
        errors.append("空文档应返回 400")

    # 7) 超长截断
    long_text = extract_docx_text(doc_bytes, max_chars=10)
    print(f"[7] 截断 max_chars=10 -> len={len(long_text)} 含截断标记={'已截断' in long_text}")
    if "已截断" not in long_text:
        errors.append("超长文档未截断")

    # 清理
    with SessionLocal() as db:
        _cleanup(db)
        aic = db.execute(text("SELECT COUNT(*) FROM ai_generation_record")).scalar_one()
        sc = db.execute(text("SELECT COUNT(*) FROM snapshot_chain")).scalar_one()
        cc = db.execute(text("SELECT COUNT(*) FROM test_case")).scalar_one()
    print(f"[cleanup-check] ai_generation_record={aic} snapshot_chain={sc} test_case={cc}")

    print()
    if errors:
        print(f"[FAIL] Word 上传生成自测未通过，共 {len(errors)} 处问题：")
        for e in errors:
            print("   - " + e)
        return 1
    print("[PASS] Word 上传生成自测通过（解析段落+表格/上传预览/留痕含文档/确认落库/格式拦截/损坏拦截/空文档/截断）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
