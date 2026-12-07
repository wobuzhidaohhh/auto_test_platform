"""Step 4 自测：起本地目标服务，验证 HTTP 执行引擎 + task_record。

运行： python scripts/verify_engine.py
"""
import json
import pathlib
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import delete, text  # noqa: E402

from app.db.models.environment import Environment  # noqa: E402
from app.db.models.task import TaskRecord  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402
from app.main import app  # noqa: E402

ENV_NAME = "自测环境-engine"


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):  # 静默
        pass

    def _send(self, code, payload, content_type="application/json"):
        body = payload.encode("utf-8") if isinstance(payload, str) else json.dumps(payload).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", content_type)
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
        if self.path.startswith("/api/ping"):
            self._send(200, {"pong": True, "x_env": self.headers.get("X-Env")})
        elif self.path.startswith("/api/item/"):
            item_id = self.path.rstrip("/").rsplit("/", 1)[-1]
            self._send(200, {"ok": True, "item_id": item_id})
        elif self.path.startswith("/api/slow"):
            time.sleep(3)
            self._send(200, {"slow": True})
        elif self.path.startswith("/api/badjson"):
            self._send(200, "{not valid json", content_type="application/json")
        else:
            self._send(404, {"error": "not found"})

    def do_POST(self):
        if self.path.startswith("/api/create"):
            self._send(200, {"id": 123, "data": {"orderNo": "A001"}})
        elif self.path.startswith("/api/confirm"):
            body = self._read_json()
            if body.get("order_id") == "A001":
                self._send(200, {"ok": True, "order_id": body.get("order_id")})
            else:
                self._send(400, {"ok": False, "got": body})
        else:
            self._send(404, {"error": "not found"})


class QuietServer(ThreadingHTTPServer):
    """屏蔽慢请求被客户端超时断开后写回失败的无害告警。"""

    def handle_error(self, request, client_address):
        pass


def main() -> int:
    errors: list[str] = []
    srv = QuietServer(("127.0.0.1", 0), Handler)
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base_url = f"http://127.0.0.1:{port}"
    print(f"[0] 本地目标服务: {base_url}")

    client = TestClient(app)
    created_tasks: list[int] = []
    env_id = None
    try:
        for it in client.get("/api/v1/environments", params={"env_name": ENV_NAME}).json()["data"]:
            client.delete(f"/api/v1/environments/{it['id']}")

        env_id = client.post("/api/v1/environments", json={
            "env_name": ENV_NAME, "base_url": base_url, "headers": {"X-Env": "E1"}, "create_user": "tester",
        }).json()["data"]["id"]
        print(f"[1] 环境已建 id={env_id}（公共 header X-Env=E1）")

        # 2) 调试执行（不落库）+ 验证 env header 注入
        d = client.post("/api/v1/engine/run", json={
            "env_id": env_id, "persist": False, "steps": [{"api_path": "/api/ping", "method": "GET"}],
        }).json()["data"]
        s0 = d["report"]["steps"][0]
        print(f"[2] 调试执行 -> {s0['status_code']} resp={s0['response_body']}")
        if d["status"] != "成功":
            errors.append("调试执行应为成功")
        if (s0["response_body"] or {}).get("x_env") != "E1":
            errors.append("环境公共 header 未注入")

        # 3) 串行链路 + param_map，落库
        d = client.post("/api/v1/engine/run", json={
            "env_id": env_id, "task_type": "snapshot", "rel_id": 0, "persist": True,
            "steps": [
                {"api_path": "/api/create", "method": "POST", "request_body": {"name": "order"}},
                {"api_path": "/api/confirm", "method": "POST", "request_body": {"order_id": None},
                 "param_map": {"order_id": "prev.data.orderNo"}},
                # 路径变量替换：{item_id} 取自第 1 步响应体
                {"api_path": "/api/item/{item_id}", "method": "GET",
                 "param_map": {"item_id": "steps[0].id"}},
            ],
        }).json()["data"]
        task_id = d["task_id"]
        created_tasks.append(task_id)
        s1 = d["report"]["steps"][1]
        print(f"[3] 链路落库 task_id={task_id} status={d['status']} confirm.req={s1['request_body']}")
        if d["status"] != "成功":
            errors.append("链路应为成功")
        if (s1["request_body"] or {}).get("order_id") != "A001":
            errors.append("param_map 未注入下游入参")

        s2 = d["report"]["steps"][2]
        print(f"[3c] 路径变量替换 -> url={s2['url']} status={s2['status_code']} resp={s2['response_body']}")
        if "/api/item/123" not in (s2.get("url") or ""):
            errors.append(f"param_map 未替换路径变量: {s2.get('url')}")

        # 4) 任务详情
        det = client.get(f"/api/v1/tasks/{task_id}").json()["data"]
        print(f"[4] 任务详情 status={det['status']} passed={det['report']['passed']} log_len={len(det['run_log'])}")
        if det["status"] != "成功" or det["report"]["passed"] != 3:
            errors.append("任务详情不正确")
        if not det["run_log"]:
            errors.append("run_log 为空")

        # 5) 任务列表筛选
        lst = client.get("/api/v1/tasks", params={"task_type": "snapshot"}).json()["data"]
        print(f"[5] 任务列表(task_type=snapshot) {len(lst)} 条")
        if task_id not in [x["id"] for x in lst]:
            errors.append("列表未包含刚建任务")

        # 6) 超时
        d = client.post("/api/v1/engine/run", json={
            "base_url": base_url, "timeout": 1, "steps": [{"api_path": "/api/slow", "method": "GET"}],
        }).json()["data"]
        created_tasks.append(d["task_id"])
        s = d["report"]["steps"][0]
        print(f"[6] 超时 status={d['status']} error={s['error']}")
        if d["status"] != "失败" or "超时" not in (s["error"] or ""):
            errors.append("超时未正确捕获")

        # 7) 连接失败
        d = client.post("/api/v1/engine/run", json={
            "base_url": "http://127.0.0.1:1", "steps": [{"api_path": "/api/ping", "method": "GET"}],
        }).json()["data"]
        created_tasks.append(d["task_id"])
        s = d["report"]["steps"][0]
        print(f"[7] 连接失败 status={d['status']} error={(s['error'] or '')[:45]}")
        if d["status"] != "失败" or "连接失败" not in (s["error"] or ""):
            errors.append("连接失败未正确捕获")

        # 8) 解析失败
        d = client.post("/api/v1/engine/run", json={
            "base_url": base_url, "steps": [{"api_path": "/api/badjson", "method": "GET"}],
        }).json()["data"]
        created_tasks.append(d["task_id"])
        s = d["report"]["steps"][0]
        print(f"[8] 解析失败 status={d['status']} error={s['error']}")
        if "解析失败" not in (s["error"] or ""):
            errors.append("JSON 解析失败未正确捕获")
    finally:
        srv.shutdown()
        with SessionLocal() as db:
            if created_tasks:
                db.execute(delete(TaskRecord).where(TaskRecord.id.in_(created_tasks)))
            if env_id:
                db.execute(delete(Environment).where(Environment.id == env_id))
            db.commit()
        print(f"[cleanup] 已删除测试任务 {created_tasks} 与环境 id={env_id}")
        with SessionLocal() as db:
            tc = db.execute(text("SELECT COUNT(*) FROM task_record")).scalar_one()
            ec = db.execute(text("SELECT COUNT(*) FROM environment")).scalar_one()
        print(f"[cleanup-check] task_record 行数={tc}  environment 行数={ec}")

    print()
    if errors:
        print(f"[FAIL] 引擎自测未通过，共 {len(errors)} 处问题：")
        for e in errors:
            print("   - " + e)
        return 1
    print("[PASS] HTTP 引擎 + task_record 自测通过（调试/param_map/详情/列表/超时/连接失败/解析失败）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
