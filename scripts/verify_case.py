"""Step 6 自测：起本地目标服务，验证测试用例库（接口用例执行 + 断言 + 批量 + 功能用例存储）。

运行： python scripts/verify_case.py
"""
import json
import pathlib
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import delete, text  # noqa: E402

from app.db.models.environment import Environment  # noqa: E402
from app.db.models.task import TaskRecord  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402
from app.main import app  # noqa: E402

ENV_NAME = "自测环境-case"
BUSINESS = "BC-CASE-VERIFY"


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def _send(self, code, payload):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b"{}"
        try:
            body = json.loads(raw or b"{}")
        except ValueError:
            body = {}
        if self.path.startswith("/api/create"):
            self._send(200, {"id": 123, "data": {"orderNo": "A001", "status": "ok"}})
        elif self.path.startswith("/api/confirm"):
            self._send(200 if body.get("order_id") == "A001" else 400, {"ok": body.get("order_id") == "A001"})
        elif self.path.startswith("/api/fail"):
            self._send(500, {"error": "boom"})
        else:
            self._send(404, {"error": "not found"})


class QuietServer(ThreadingHTTPServer):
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
    task_ids: list[int] = []
    env_id = None
    try:
        for it in client.get("/api/v1/cases", params={"business_code": BUSINESS}).json()["data"]:
            client.delete(f"/api/v1/cases/{it['id']}")
        for it in client.get("/api/v1/environments", params={"env_name": ENV_NAME}).json()["data"]:
            client.delete(f"/api/v1/environments/{it['id']}")
        env_id = client.post("/api/v1/environments", json={
            "env_name": ENV_NAME, "base_url": base_url,
        }).json()["data"]["id"]

        # 1) 接口用例（断言通过）
        c_ok = client.post("/api/v1/cases", json={
            "case_name": "创建订单正向", "case_type": "interface", "business_code": BUSINESS,
            "api_path": "/api/create", "method": "POST", "request_body": {"name": "po"},
            "expect_result": {"status_code": 200, "json_path": {"data.orderNo": "A001"},
                              "json_contains": {"data": {"status": "ok"}}},
            "remark": "正向",
        }).json()["data"]
        print(f"[1] 接口用例已建 id={c_ok['id']} type={c_ok['case_type']}")
        d = client.post(f"/api/v1/cases/{c_ok['id']}/execute", json={"env_id": env_id}).json()["data"]
        task_ids.append(d["task_id"])
        asserts = d["report"]["steps"][0]["assertions"]
        print(f"[1b] 执行 status={d['status']} assertions={[(a['type'], a['passed']) for a in asserts]}")
        if d["status"] != "成功" or not all(a["passed"] for a in asserts):
            errors.append("断言通过的用例应成功")

        # 2) 接口用例（断言失败）
        c_bad = client.post("/api/v1/cases", json={
            "case_name": "创建订单-断言错", "case_type": "interface", "business_code": BUSINESS,
            "api_path": "/api/create", "method": "POST", "request_body": {"name": "po"},
            "expect_result": {"json_path": {"data.orderNo": "WRONG"}},
        }).json()["data"]
        d = client.post(f"/api/v1/cases/{c_bad['id']}/execute", json={"env_id": env_id}).json()["data"]
        task_ids.append(d["task_id"])
        print(f"[2] 断言失败用例 status={d['status']}（应为失败）")
        if d["status"] != "失败":
            errors.append("断言失败用例应为失败")

        # 3) 功能用例不可执行
        c_func = client.post("/api/v1/cases", json={
            "case_name": "登录功能用例", "case_type": "functional", "business_code": BUSINESS,
            "request_body": {"步骤": ["打开登录页", "输入账号密码", "点击登录"]},
            "expect_result": {"预期": "进入首页"},
        }).json()["data"]
        r = client.post(f"/api/v1/cases/{c_func['id']}/execute", json={"env_id": env_id}).json()
        print(f"[3] 功能用例执行 -> code={r.get('code')} msg={r.get('msg')}")
        if r.get("code") != 400:
            errors.append("功能用例执行应返回 400")

        # 3b) 接口用例缺 api_path -> 400
        r = client.post("/api/v1/cases", json={
            "case_name": "缺路径", "case_type": "interface", "business_code": BUSINESS,
        }).json()
        print(f"[3b] 缺 api_path -> code={r.get('code')}")
        if r.get("code") != 400:
            errors.append("接口用例缺 api_path 应返回 400")

        # 4) 列表筛选
        lst = client.get("/api/v1/cases", params={"business_code": BUSINESS, "case_type": "interface"}).json()["data"]
        print(f"[4] 接口用例列表 {len(lst)} 条")
        if len(lst) != 2:
            errors.append(f"接口用例列表应为 2 条，实际 {len(lst)}")

        # 5) 更新
        upd = client.put(f"/api/v1/cases/{c_ok['id']}", json={"remark": "已更新备注"}).json()["data"]
        print(f"[5] 更新 -> remark={upd['remark']}")
        if upd["remark"] != "已更新备注":
            errors.append("更新用例失败")

        # 6) 批量执行：1 成功 + 1 失败 + 1 跳过
        b = client.post("/api/v1/cases/batch-execute", json={
            "case_ids": [c_ok["id"], c_bad["id"], c_func["id"]], "env_id": env_id,
        }).json()["data"]
        task_ids += [x["task_id"] for x in b["items"] if x.get("task_id")]
        print(f"[6] 批量执行 total={b['total']} success={b['success']} failed={b['failed']} skipped={b['skipped']}")
        if (b["success"], b["failed"], b["skipped"]) != (1, 1, 1):
            errors.append(f"批量结果不正确: {b}")

        # 7) 删除
        for cid in [c_ok["id"], c_bad["id"], c_func["id"]]:
            if client.delete(f"/api/v1/cases/{cid}").json().get("code") != 200:
                errors.append(f"删除用例失败: {cid}")
        if client.get(f"/api/v1/cases/{c_ok['id']}").status_code != 404:
            errors.append("删除后仍可查")
        print("[7] 删除用例 -> OK")
    finally:
        srv.shutdown()
        with SessionLocal() as db:
            db.execute(text("DELETE FROM test_case WHERE business_code = :b"), {"b": BUSINESS})
            if task_ids:
                db.execute(delete(TaskRecord).where(TaskRecord.id.in_(task_ids)))
            if env_id:
                db.execute(delete(Environment).where(Environment.id == env_id))
            db.commit()
            tc = db.execute(text("SELECT COUNT(*) FROM task_record")).scalar_one()
            cc = db.execute(text("SELECT COUNT(*) FROM test_case")).scalar_one()
        print(f"[cleanup-check] task_record={tc} test_case={cc}")

    print()
    if errors:
        print(f"[FAIL] 用例库自测未通过，共 {len(errors)} 处问题：")
        for e in errors:
            print("   - " + e)
        return 1
    print("[PASS] 测试用例库自测通过（接口用例执行+断言/断言失败/功能用例存储+拒执行/筛选/更新/批量/删除）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
