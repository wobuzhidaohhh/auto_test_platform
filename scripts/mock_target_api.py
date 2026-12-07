"""本地 Mock 目标 API —— 供前端验证「链路执行 / param_map 传参」用。

启动： python scripts/mock_target_api.py          （默认端口 8899，常驻）
接口：
  GET  /health                        -> {"status":"up"}
  POST /api/order/create              -> {"code":200,"data":{"orderId":"ORDER-123"}}
  POST /api/order/{order_id}/audit    -> {"code":200,"data":{"orderId":"<路径里的id>","status":"audited"}}
  POST /api/stock/outbound            -> {"code":200,"data":{"orderId":"<请求体的order_id>","status":"outbound"}}

在「环境管理」建一个环境，base_url 填 http://127.0.0.1:8899 即可在界面里跑链路。
"""
import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8899


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):  # 静默
        pass

    def _send(self, code, payload):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self):
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b"{}"
        try:
            return json.loads(raw or b"{}")
        except ValueError:
            return {}

    def do_GET(self):
        if self.path.startswith("/health"):
            self._send(200, {"status": "up"})
        else:
            self._send(404, {"detail": "not found"})

    def do_POST(self):
        path = self.path.split("?")[0]
        body = self._read_json()
        if path.endswith("/create"):
            self._send(200, {"code": 200, "data": {"orderId": "ORDER-123"}})
        elif path.endswith("/audit"):
            order_id = path.rstrip("/").split("/")[-2]  # 路径变量来自 param_map
            self._send(200, {"code": 200, "data": {"orderId": order_id, "status": "audited"}})
        elif path.endswith("/outbound"):
            self._send(200, {"code": 200, "data": {"orderId": body.get("order_id"), "status": "outbound"}})
        else:
            self._send(404, {"detail": "not found"})


if __name__ == "__main__":
    server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    print(f"Mock 目标 API 已启动: http://127.0.0.1:{PORT}  (Ctrl+C 停止)")
    server.serve_forever()
