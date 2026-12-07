"""演示：一键执行整条业务链路，观察 param_map 上下游传参（本地 Mock API）。

运行： python scripts/demo_chain_run.py [business_code]
默认 business_code=purchase-both
"""
import json
import pathlib
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402

BUSINESS = sys.argv[1] if len(sys.argv) > 1 else "purchase-both"
ENV_NAME = "链路演示环境"


class Handler(BaseHTTPRequestHandler):
    """模拟采购接口：create 返回 orderId，下游按路径/请求体接收它。"""

    def log_message(self, *args):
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

    def do_POST(self):
        path = self.path.split("?")[0]
        body = self._read_json()
        if path.endswith("/create"):
            self._send(200, {"code": 200, "data": {"orderId": "ORDER-123"}})
        elif path.endswith("/audit"):
            # orderId 来自路径变量（param_map 替换）
            order_id = path.rstrip("/").split("/")[-2]
            self._send(200, {"code": 200, "data": {"orderId": order_id, "status": "audited"}})
        elif path.endswith("/outbound"):
            # orderId 来自请求体（param_map 注入 body）
            self._send(200, {"code": 200, "data": {"orderId": body.get("order_id"), "status": "outbound"}})
        else:
            self._send(404, {"detail": "not found"})


class QuietServer(ThreadingHTTPServer):
    def handle_error(self, request, client_address):
        pass


def main() -> int:
    srv = QuietServer(("127.0.0.1", 0), Handler)
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base_url = f"http://127.0.0.1:{port}"

    client = TestClient(app)

    # 建/复用演示环境
    envs = client.get("/api/v1/environments", params={"env_name": ENV_NAME}).json()["data"]
    env_id = envs[0]["id"] if envs else client.post("/api/v1/environments", json={
        "env_name": ENV_NAME, "base_url": base_url, "create_user": "demo",
    }).json()["data"]["id"]
    if envs:
        client.put(f"/api/v1/environments/{env_id}", json={"base_url": base_url})

    chains = client.get("/api/v1/snapshots", params={"business_code": BUSINESS}).json()["data"]
    if not chains:
        # 兜底：从该业务最近一条 AI 生成记录里取链路并落库
        for rec in client.get("/api/v1/ai/records", params={"business_code": BUSINESS}).json()["data"]:
            raw = rec.get("ai_raw_output") or {}
            if raw.get("chain"):
                created = client.post("/api/v1/snapshots", json={
                    "chain_name": raw["chain"].get("chain_name") or f"{BUSINESS} 业务链路",
                    "business_code": BUSINESS,
                    "description": raw["chain"].get("description"),
                    "nodes": raw["chain"].get("nodes") or [],
                }).json()
                if created.get("code") == 200:
                    chains = [created["data"]]
                    print(f"[+] 已从 AI 记录 #{rec['id']} 补建链路：{created['data']['chain_name']}")
                break
    if not chains:
        print(f"!! 没有找到业务 {BUSINESS} 的链路，请先跑 scripts\\ai_agent_run.py {BUSINESS} ... --save")
        return 1
    chain = chains[0]

    result = client.post(f"/api/v1/snapshots/{chain['id']}/execute", json={"env_id": env_id}).json()["data"]
    steps = (result.get("report") or {}).get("steps") or []

    out = {
        "business": BUSINESS, "chain_id": chain["id"], "chain_name": chain["chain_name"],
        "env": ENV_NAME, "base_url": base_url,
        "status": result.get("status"), "task_id": result.get("task_id"),
        "steps": [{
            "sort": s["sort"], "method": s["method"], "api_path": s["api_path"], "url": s["url"],
            "request_body": s.get("request_body"), "status_code": s.get("status_code"),
            "response_body": s.get("response_body"), "success": s.get("success"), "error": s.get("error"),
        } for s in steps],
    }
    path = pathlib.Path(__file__).with_name("_demo_chain.json")
    path.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"链路：{chain['chain_name']}  status={result.get('status')}  task_id={result.get('task_id')}")
    for s in out["steps"]:
        print(f"  第{s['sort']}步 {s['method']} {s['url']}")
        print(f"       请求体={s['request_body']}  →  {s['status_code']} {s['response_body']}")
    print("结果文件:", path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
