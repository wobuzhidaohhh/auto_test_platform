"""飞书客户端（Mock 预留）。

当前为 Mock：fetch_doc_content() 返回固定文档内容（可用 mock_text 覆盖，便于自测）。
对接飞书开放平台时，仅需替换 fetch_doc_content() 的内部实现即可。
"""

# Mock 文档内容：每行形如 `METHOD /path {...}`，代表一个接口
DEFAULT_DOC_CONTENT = """\
POST /api/purchase/create {"sku": "SKU-001", "qty": 10}
POST /api/purchase/{order_id}/audit {"order_id": ""}
GET /api/stock/list
"""


def fetch_doc_content(doc_url: str, mock_text: str | None = None) -> str:
    """拉取飞书文档最新内容。mock_text 非空时直接返回（自测/调试用）。"""
    if mock_text is not None:
        return mock_text
    return DEFAULT_DOC_CONTENT
