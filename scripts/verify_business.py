"""业务模块自测：business 表 + 功能/接口用例分表 + 业务级回归执行。

运行： python scripts/verify_business.py
"""
import json
import pathlib
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import delete, text  # noqa: E402

from app.db.models.task import TaskRecord  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402
from app.main import app  # noqa: E402

BC = "BC-BIZ-VERIFY"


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
        self.rfile.read(length)
        self._send(200, {"ok": True, "data": {"status": "created"}})


class QuietServer(ThreadingHTTPServer):
    def handle_error(self, request, client_address):
        pass


def _cleanup(db, task_ids):
    db.execute(text("DELETE FROM test_case WHERE business_code=:b"), {"b": BC})
    db.execute(text("DELETE FROM business WHERE business_code=:b"), {"b": BC})
    if task_ids:
        db.execute(delete(TaskRecord).where(TaskRecord.id.in_(task_ids)))
    db.commit()


def main() -> int:
    errors: list[str] = []
    srv = QuietServer(("127.0.0.1", 0), Handler)
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base_url = f"http://127.0.0.1:{port}"

    client = TestClient(app)
    task_ids: list[int] = []
    with SessionLocal() as db:
        _cleanup(db, task_ids)
    try:
        # 1) 新建业务
        biz = client.post("/api/v1/businesses", json={
            "business_name": "采购全流程", "business_code": BC, "description": "采购->审核->出库",
        }).json()["data"]
        print(f"[1] 业务已建 id={biz['id']} code={biz['business_code']} name={biz['business_name']}")
        # 重名 -> 400
        if client.post("/api/v1/businesses", json={"business_name": "x", "business_code": BC}).json()["code"] != 400:
            errors.append("业务重名未拦截")

        # 2) 功能用例（6 字段）+ 接口用例
        func_case = client.post("/api/v1/cases", json={
            "case_name": "采购全流程-功能用例", "case_type": "functional", "business_code": BC,
            "case_no": "FUNC-001", "module": "采购", "precondition": "已登录且有库存权限",
            "steps": "1. 创建采购单\n2. 审核通过\n3. 执行出库", "expected": "库存扣减，单据状态=已出库",
        }).json()["data"]
        if_case = client.post("/api/v1/cases", json={
            "case_name": "创建采购单-正向", "case_type": "interface", "business_code": BC,
            "api_path": "/api/create", "method": "POST", "request_body": {"qty(数量)": 10},
            "expect_result": {"province(省)": "浙江省"}, "case_no": "IF-001", "module": "采购",
            "rule_group": "全闸=true; 渠道", "legacy_no": "LEG-001", "priority": "P1",
            "input_fields": ["qty(数量)"], "output_fields": ["province(省)"], "precondition": "通道=normal",
        }).json()["data"]
        print(f"[2] 功能用例={func_case['id']}({func_case['case_no']}/{func_case['module']}) "
              f"接口用例={if_case['id']}(入参={if_case.get('input_fields')} 规则={if_case.get('rule_group')})")
        if func_case["steps"] != "1. 创建采购单\n2. 审核通过\n3. 执行出库" or func_case["expected"] != "库存扣减，单据状态=已出库":
            errors.append("功能用例 6 字段未正确保存")
        if if_case.get("input_fields") != ["qty(数量)"] or if_case.get("rule_group") != "全闸=true; 渠道":
            errors.append("接口用例新字段未正确保存")

        # 3) 业务列表：分开统计
        row = next(x for x in client.get("/api/v1/businesses").json()["data"] if x["business_code"] == BC)
        print(f"[3] 业务总览 功能={row['functional_count']} 接口={row['interface_count']} 版本={row['snapshot_versions']}")
        if row["business_name"] != "采购全流程" or row["functional_count"] != 1 or row["interface_count"] != 1:
            errors.append(f"业务总览统计不正确: {row}")

        # 4) 业务级回归执行（只跑接口用例）
        res = client.post("/api/v1/cases/business-execute", json={"business_code": BC, "base_url": base_url}).json()["data"]
        task_ids += [x["task_id"] for x in res["items"] if x.get("task_id")]
        print(f"[4] 业务级执行 total={res['total']} success={res['success']} failed={res['failed']} skipped={res['skipped']}")
        if (res["total"], res["success"], res["failed"], res["skipped"]) != (1, 1, 0, 0):
            errors.append(f"业务级执行结果不正确: {res}")

        # 5) 功能用例人工回填「实际结果」
        upd = client.put(f"/api/v1/cases/{func_case['id']}", json={"actual": "通过"}).json()["data"]
        print(f"[5] 回填实际结果 actual={upd['actual']}")
        if upd["actual"] != "通过":
            errors.append("实际结果回填失败")

        # 6) 删除业务
        if client.delete(f"/api/v1/businesses/{BC}").json()["code"] != 200:
            errors.append("删除业务失败")
    finally:
        srv.shutdown()
        with SessionLocal() as db:
            _cleanup(db, task_ids)
            bc = db.execute(text("SELECT COUNT(*) FROM business WHERE business_code=:b"), {"b": BC}).scalar_one()
            cc = db.execute(text("SELECT COUNT(*) FROM test_case WHERE business_code=:b"), {"b": BC}).scalar_one()
        print(f"[cleanup-check] business={bc} test_case={cc}")

    print()
    if errors:
        print(f"[FAIL] 业务模块自测未通过，共 {len(errors)} 处问题：")
        for e in errors:
            print("   - " + e)
        return 1
    print("[PASS] 业务模块自测通过（业务CRUD/功能6字段/接口分离统计/业务级回归/实际结果回填）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
