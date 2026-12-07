"""Agent 模式自测：本地起一个「SSE 假 Agent」，验证流式解析 + 真实字段归一化 + 落库。

运行： python scripts/verify_ai_agent.py
"""
import json
import pathlib
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.core.config import settings  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402
from app.main import app  # noqa: E402

BC = "BC-AI-AGENT"

# 复刻真实 Agent 的输出结构（case_name / precondition / step / expect_result）
FAKE_ANSWER = {
    "business_code": BC,
    "case_list": [
        {"case_name": "正常流程-查询订单地址", "precondition": "通道=normal；开关=on",
         "step": "1. 调用 POST /api/order/check，入参 qty=1、channel=normal、country=US\n2. 查看返回结果",
         "expect_result": "1. 返回 200\n2. 出参 province、city、area、street 均有值"},
        {"case_name": "异常-qty为负数", "precondition": "开关=on",
         "step": "1. 调用 POST /api/order/check，入参 qty=-1、channel=normal、country=US\n2. 查看返回结果",
         "expect_result": "1. 返回参数校验失败"},
    ],
}


class Handler(BaseHTTPRequestHandler):
    last_request: dict = {}

    def log_message(self, *args):
        pass

    def do_POST(self):
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b"{}"
        try:
            Handler.last_request = json.loads(raw or b"{}")
        except ValueError:
            Handler.last_request = {}

        answer = json.dumps(FAKE_ANSWER, ensure_ascii=False)
        chunks = [answer[i:i + 40] for i in range(0, len(answer), 40)]
        events = [
            'event: run.started\ndata: {"type":"run.started","conversation_id":"c1"}\n',
            'data: {"type":"trace","stage":"plan","label":"规划"}\n',
            *[f'data: {json.dumps({"type": "token", "content": c}, ensure_ascii=False)}\n' for c in chunks],
            'data: {"type":"done"}\n',
        ]
        body = "\n".join(events).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class QuietServer(ThreadingHTTPServer):
    def handle_error(self, request, client_address):
        pass


def _cleanup(db):
    db.execute(text("DELETE FROM test_case WHERE business_code=:b"), {"b": BC})
    db.execute(text("DELETE FROM business WHERE business_code=:b"), {"b": BC})
    db.execute(text("DELETE FROM ai_generation_record WHERE business_code=:b"), {"b": BC})
    db.commit()


def main() -> int:
    errors: list[str] = []
    srv = QuietServer(("127.0.0.1", 0), Handler)
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    old_mode = settings.AI_MODE
    settings.AI_MODE = "agent"
    settings.AI_BASE_URL = f"http://127.0.0.1:{port}"
    settings.AI_INVOKE_PATH = "/api/v1/agents/xxx/messages"
    settings.AI_AGENT_CODE = "xxx"
    settings.AI_API_KEY = "test-key"
    settings.AI_USER_ID = "xinqi"

    client = TestClient(app)
    with SessionLocal() as db:
        _cleanup(db)
    try:
        gen = client.post("/api/v1/ai/generate", json={
            "business_code": BC, "prompt": "请生成测试用例",
        }).json()["data"]
        cases = gen["preview"]["cases"]
        print(f"[1] SSE 解析 -> status={gen['status']} model={gen['model_name']} cases={len(cases)}")
        print(f"    请求体={Handler.last_request}")

        if "message" not in Handler.last_request or Handler.last_request.get("user_id") != "xinqi":
            errors.append(f"请求体不正确: {Handler.last_request}")
        if BC not in Handler.last_request.get("message", ""):
            errors.append("message 里未带上 business_code")

        c0 = cases[0]
        print(f"[2] 归一化 -> type={c0['case_type']} {c0['method']} {c0['api_path']}")
        print(f"    入参字段={c0['input_fields']} 入参值={c0['request_body']}")
        print(f"    出参字段={c0['output_fields']}")
        print(f"    步骤={c0['steps'][:40]!r}  预期={c0['expected'][:30]!r}")
        if len(cases) != 2:
            errors.append(f"用例条数不正确: {len(cases)}")
        if c0["case_type"] != "interface" or c0["api_path"] != "/api/order/check" or c0["method"] != "POST":
            errors.append("未从 step 解析出 方法/路径")
        if c0["input_fields"] != ["qty", "channel", "country"]:
            errors.append(f"入参字段解析不正确: {c0['input_fields']}")
        if (c0["request_body"] or {}).get("qty") != "1":
            errors.append(f"入参值解析不正确: {c0['request_body']}")
        if c0["output_fields"] != ["province", "city", "area", "street"]:
            errors.append(f"出参字段解析不正确: {c0['output_fields']}")
        if not (c0["expected"] or "").startswith("1. 返回 200"):
            errors.append("预期结果未映射到 expected")

        # 2b) Agent 没给链路时，平台应按接口自动编排（去重后 1 个节点）
        chain = gen["preview"].get("chain") or {}
        print(f"[2b] 自动编排链路 -> {chain.get('chain_name')} nodes={len(chain.get('nodes') or [])}")
        if len(chain.get("nodes") or []) != 1:
            errors.append(f"链路自动编排不正确: {chain}")

        conf = client.post("/api/v1/ai/generate/confirm", json={
            "record_id": gen["record_id"], "save_chain": False, "save_cases": True,
        }).json()["data"]
        rows = client.get("/api/v1/cases", params={"business_code": BC}).json()["data"]
        print(f"[3] 确认落库 status={conf['status']} 用例={len(rows)} 条")
        if len(rows) != 2:
            errors.append("确认后用例未正确落库")

        # 4) 中文 key 的链路 + param_map 归一化
        from app.services.ai_client import normalize_payload  # noqa: E402

        raw = normalize_payload({
            "business_code": "X",
            "链路": {"链路名称": "采购链路", "节点": [
                {"序号": 1, "中文名": "创建订单", "方法": "post", "路径": "/api/order/create",
                 "请求体": {"qty": 1}},
                {"序号": 2, "中文名": "审核订单", "方法": "POST", "路径": "/api/order/{id}/audit",
                 "请求体": {"order_id": None}, "参数映射": {"order_id": "prev.data.orderId"}},
            ]},
            "case_list": [],
        }, "X")
        nodes = (raw.get("chain") or {}).get("nodes") or []
        print(f"[4] 中文链路归一化 -> nodes={len(nodes)} "
              f"param_map={nodes[1].get('param_map') if len(nodes) > 1 else None}")
        if len(nodes) != 2 or nodes[0]["method"] != "POST" or nodes[0]["api_path"] != "/api/order/create":
            errors.append(f"中文链路归一化不正确: {nodes}")
        if (nodes[1].get("param_map") or {}).get("order_id") != "prev.data.orderId":
            errors.append("param_map 未正确保留")
    finally:
        srv.shutdown()
        settings.AI_MODE = old_mode
        with SessionLocal() as db:
            _cleanup(db)
        print(f"[cleanup] AI_MODE 已还原={settings.AI_MODE}")

    print()
    if errors:
        print(f"[FAIL] Agent 自测未通过，共 {len(errors)} 处问题：")
        for e in errors:
            print("   - " + e)
        return 1
    print("[PASS] Agent 自测通过（SSE 流解析 + 真实字段归一化 + 从 step 解析接口/入参 + 落库）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
