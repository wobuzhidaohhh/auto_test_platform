"""Word(.docx) 文档解析：按文档顺序提取正文段落 + 表格，转成纯文本喂给 AI 生成。

- 段落：保留原文顺序，空段落跳过；
- 表格：转 Markdown 表格文本（首行为表头），便于模型识别接口字段；
- 超长截断：max_chars 限制提取文本长度（settings.AI_DOC_MAX_CHARS），避免超出 Agent 消息长度。

仅支持 .docx（Office Open XML）；老 .doc 二进制格式请先另存为 .docx。
"""
import io

from docx import Document
from docx.oxml.ns import qn
from docx.table import Table
from docx.text.paragraph import Paragraph


def _table_to_markdown(table: Table) -> str:
    """表格 → Markdown 文本（合并单元格会重复文本，可接受）。"""
    rows = [
        [cell.text.strip().replace("\n", " ") for cell in row.cells]
        for row in table.rows
    ]
    rows = [r for r in rows if any(r)]
    if not rows:
        return ""
    width = max(len(r) for r in rows)
    lines = ["| " + " | ".join(r + [""] * (width - len(r))) + " |" for r in rows]
    lines.insert(1, "|" + "---|" * width)  # 表头分隔行
    return "\n".join(lines)


def extract_docx_text(data: bytes, max_chars: int | None = None) -> str:
    """从 .docx 字节流提取文本；解析失败抛异常（由调用方转成 400）。"""
    doc = Document(io.BytesIO(data))
    parts: list[str] = []
    # 按 body 子元素顺序遍历，保证段落/表格的先后关系与原文档一致
    for child in doc.element.body.iterchildren():
        if child.tag == qn("w:p"):
            text = Paragraph(child, doc).text.strip()
            if text:
                parts.append(text)
        elif child.tag == qn("w:tbl"):
            md = _table_to_markdown(Table(child, doc))
            if md:
                parts.append(md)
    text = "\n".join(parts)
    if max_chars is not None and len(text) > max_chars:
        text = text[:max_chars] + "\n…（文档过长，已截断）"
    return text
