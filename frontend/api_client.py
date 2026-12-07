"""前端访问后端 FastAPI 的 HTTP 客户端。

用法：
    ApiClient()                          # 访问 http://127.0.0.1:8000（先启动 uvicorn）
    ApiClient(session=TestClient(app))   # 自测：直接打 ASGI 应用，无需起服务
"""
import requests

DEFAULT_BASE_URL = "http://127.0.0.1:8000"


class ApiClient:
    def __init__(self, base_url: str = DEFAULT_BASE_URL, session=None):
        self.base_url = base_url.rstrip("/")
        self.session = session or requests.Session()

    def _url(self, path: str) -> str:
        return f"{self.base_url}/api/v1{path}"

    def _req(self, method: str, path: str, **kwargs) -> dict:
        kwargs.setdefault("timeout", 60)
        try:
            resp = self.session.request(method, self._url(path), **kwargs)
        except Exception as exc:  # noqa: BLE001
            return {"code": 0, "msg": f"请求失败: {exc}", "data": None}
        try:
            return resp.json()
        except Exception:  # noqa: BLE001
            return {"code": resp.status_code, "msg": getattr(resp, "text", ""), "data": None}

    def get(self, path: str, **kw) -> dict:
        return self._req("GET", path, **kw)

    def post(self, path: str, **kw) -> dict:
        return self._req("POST", path, **kw)

    def put(self, path: str, **kw) -> dict:
        return self._req("PUT", path, **kw)

    def patch(self, path: str, **kw) -> dict:
        return self._req("PATCH", path, **kw)

    def delete(self, path: str, **kw) -> dict:
        return self._req("DELETE", path, **kw)

    def health(self) -> dict:
        try:
            resp = self.session.request("GET", f"{self.base_url}/health", timeout=10)
            return resp.json()
        except Exception as exc:  # noqa: BLE001
            return {"code": 0, "msg": f"请求失败: {exc}", "data": None}
