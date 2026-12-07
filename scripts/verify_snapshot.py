"""Step 5 自测：起本地目标服务，验证长链路快照模块。

运行： python scripts/verify_snapshot.py
"""
import json
import pathlib
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import delete, text  # noqa: E402

from app.crud import snapshot as snap_crud  # noqa: E402
from app.db.models.environment import Environment  # noqa: E402
from app.db.models.task import TaskRecord  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402
from app.main import app  # noqa: E402

ENV_NAME = "自测环境-snapshot"
BUSINESS = "BC-SNAP-VERIFY"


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

    def _read_json(self):
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b"{}"
        try:
            return json.loads(raw or b"{}")
        except ValueError:
            return {}

    def do_GET(self):
        if self.path.startswith("/api/ping"):
            self._send(200, {"pong": True})
        else:
            self._send(404, {"error": "not found"})

    def do_POST(self):
        if self.path.startswith("/api/create"):
            self._send(200, {"id": 123, "data": {"orderNo": "A001"}})
        elif self.path.startswith("/api/confirm"):
            body = self._read_json()
            if body.get("order_id") == "A001":
                self._send(200, {"ok": True})
            else:
                self._send(400, {"ok": False, "got": body})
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
    chain_ids: list[int] = []
    task_ids: list[int] = []
    env_id = None
    try:
        # 前置清理
        for it in client.get("/api/v1/snapshots", params={"business_code": BUSINESS}).json()["data"]:
            client.delete(f"/api/v1/snapshots/{it['id']}")
        for it in client.get("/api/v1/environments", params={"env_name": ENV_NAME}).json()["data"]:
            client.delete(f"/api/v1/environments/{it['id']}")
        env_id = client.post("/api/v1/environments", json={
            "env_name": ENV_NAME, "base_url": base_url, "headers": {"X-Env": "E1"},
        }).json()["data"]["id"]

        # 1) 建链路
        v1 = client.post("/api/v1/snapshots", json={
            "chain_name": "采购链路", "business_code": BUSINESS, "description": "采购->确认", "create_user": "tester",
            "nodes": [
                {"api_path": "/api/create", "method": "POST", "request_body": {"name": "po"}},
                {"api_path": "/api/confirm", "method": "POST", "request_body": {"order_id": None},
                 "param_map": {"order_id": "prev.data.orderNo"}},
            ],
        }).json()["data"]
        chain_ids.append(v1["id"])
        print(f"[1] 建链路 v={v1['version']} id={v1['id']} nodes={len(v1['nodes'])} sorts={[n['sort'] for n in v1['nodes']]}")
        if v1["version"] != "v1.0" or len(v1["nodes"]) != 2 or [n["sort"] for n in v1["nodes"]] != [1, 2]:
            errors.append("建链路结果不正确")

        # 2) 列表
        lst = client.get("/api/v1/snapshots", params={"business_code": BUSINESS}).json()["data"]
        print(f"[2] 列表 -> {[(x['version'], x['node_count']) for x in lst]}")
        if not any(x["id"] == v1["id"] and x["node_count"] == 2 for x in lst):
            errors.append("列表 node_count 不正确")

        # 3) 执行整条
        d = client.post(f"/api/v1/snapshots/{v1['id']}/execute", json={"env_id": env_id}).json()["data"]
        task_ids.append(d["task_id"])
        print(f"[3] 整条执行 status={d['status']} executed={d['executed_steps']} passed={d['report']['passed']}")
        if d["status"] != "成功" or d["executed_steps"] != 2:
            errors.append("整条执行不正确")

        # 3b) stop_step=1 断点
        d = client.post(f"/api/v1/snapshots/{v1['id']}/execute", json={"env_id": env_id, "stop_step": 1}).json()["data"]
        task_ids.append(d["task_id"])
        print(f"[3b] 断点执行 stop_step=1 executed={d['executed_steps']} report.executed={d['report']['executed']}")
        if d["executed_steps"] != 1 or d["report"]["executed"] != 1:
            errors.append("stop_step 未按预期截断")

        # 4) 整条覆盖 -> 新版本
        v2 = client.put(f"/api/v1/snapshots/{v1['id']}", json={"description": "整条覆盖", "nodes": [
            {"api_path": "/api/create", "method": "POST", "request_body": {"name": "po2"}},
            {"api_path": "/api/confirm", "method": "POST", "request_body": {"order_id": None},
             "param_map": {"order_id": "prev.data.orderNo"}},
        ]}).json()["data"]
        chain_ids.append(v2["id"])
        print(f"[4] 整条覆盖 -> v={v2['version']} id={v2['id']} (旧 {v1['id']} 保留)")
        if v2["version"] != "v1.1" or v2["id"] == v1["id"]:
            errors.append("整条覆盖未生成新版本")
        if client.get(f"/api/v1/snapshots/{v1['id']}").json()["data"]["version"] != "v1.0":
            errors.append("旧版本被覆盖（应保留）")

        # 5) 单节点更新 -> 新版本
        node1_id = v2["nodes"][0]["id"]
        v3 = client.patch(f"/api/v1/snapshots/{v2['id']}/nodes/{node1_id}",
                          json={"description": "改了节点1"}).json()["data"]
        chain_ids.append(v3["id"])
        print(f"[5] 单节点更新 -> v={v3['version']} id={v3['id']} node1.desc={v3['nodes'][0]['description']}")
        if v3["version"] != "v1.2" or v3["nodes"][0]["description"] != "改了节点1":
            errors.append("单节点更新不正确")

        # 6) 回退到 v1.0 -> 新版本
        v4 = client.post(f"/api/v1/snapshots/{v1['id']}/rollback").json()["data"]
        chain_ids.append(v4["id"])
        print(f"[6] 回退到 v1.0 -> 新版本 v={v4['version']} id={v4['id']} nodes={len(v4['nodes'])}")
        if v4["version"] != "v1.3" or len(v4["nodes"]) != 2:
            errors.append("回退不正确")

        # 7) 版本列表
        vs = [x["version"] for x in client.get(f"/api/v1/snapshots/{v1['id']}/versions").json()["data"]]
        print(f"[7] 版本列表 -> {vs}")
        if vs != ["v1.0", "v1.1", "v1.2", "v1.3"]:
            errors.append(f"版本列表不正确: {vs}")

        # 8) 删除
        if client.delete(f"/api/v1/snapshots/{v1['id']}").json().get("code") != 200:
            errors.append("删除失败")
        if client.get(f"/api/v1/snapshots/{v1['id']}").status_code != 404:
            errors.append("删除后仍可查")
        chain_ids.remove(v1["id"])
        print("[8] 删除 v1.0 -> OK")
    finally:
        srv.shutdown()
        with SessionLocal() as db:
            for cid in chain_ids:
                ch = snap_crud.get_chain(db, cid)
                if ch:
                    snap_crud.delete_chain(db, ch)
            if task_ids:
                db.execute(delete(TaskRecord).where(TaskRecord.id.in_(task_ids)))
            if env_id:
                db.execute(delete(Environment).where(Environment.id == env_id))
            db.commit()
            tc = db.execute(text("SELECT COUNT(*) FROM task_record")).scalar_one()
            sc = db.execute(text("SELECT COUNT(*) FROM snapshot_chain")).scalar_one()
            nc = db.execute(text("SELECT COUNT(*) FROM snapshot_node")).scalar_one()
        print(f"[cleanup-check] task_record={tc} snapshot_chain={sc} snapshot_node={nc}")

    print()
    if errors:
        print(f"[FAIL] 快照自测未通过，共 {len(errors)} 处问题：")
        for e in errors:
            print("   - " + e)
        return 1
    print("[PASS] 长链路快照自测通过（建链/列表/整条执行/stop_step/整条覆盖新版本/单节点新版本/回退/版本列表/删除）")
    return 0


if __name__ == "__main__":
    sys.exit(main())

