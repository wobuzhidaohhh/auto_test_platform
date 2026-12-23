"""AI 客户端（Mock 预留）。

当前为 Mock：根据业务编码/提示词返回结构化的「链路 + 用例」，用于打通
「AI 生成 → 人工预览确认 → 落库」流程。

对接自研 CodeM 时，仅需替换 generate_chain_and_cases() 的内部实现，保持返回
结构不变即可，其余代码无需改动。
"""
import json
import re
from dataclasses import dataclass, field
from typing import Any

import requests

from app.core.config import settings

MODEL_NAME = "mock-codem-v0"
INSPECT_KEYWORDS = ("巡检", "变更", "对比", "检查接口")


@dataclass
class AiResult:
    intent: str  # generate / inspect
    model_name: str
    raw: dict[str, Any] = field(default_factory=dict)


def _mock_chain(business_code: str) -> dict:
    return {
        "chain_name": f"{business_code} 主流程链路",
        "description": "采购 -> 审核 -> 出库（Mock 生成）",
        "nodes": [
            {
                "sort": 1, "api_path": "/api/purchase/create", "method": "POST",
                "request_body": {"sku": "SKU-001", "qty": 10}, "param_map": None,
                "description": "创建采购单",
            },
            {
                "sort": 2, "api_path": "/api/purchase/{order_id}/audit", "method": "POST",
                "request_body": {"order_id": None}, "param_map": {"order_id": "prev.data.orderId"},
                "description": "审核采购单",
            },
            {
                "sort": 3, "api_path": "/api/stock/outbound", "method": "POST",
                "request_body": {"order_id": None}, "param_map": {"order_id": "steps[1].data.orderId"},
                "description": "出库",
            },
        ],
    }


# 提示词 → 要测的字段（Mock：按关键词匹配；真实实现由 CodeM 理解提示词）
FIELD_KEYWORDS = {
    "数量": "qty",
    "渠道": "channel",
    "国家": "country",
    "省份": "province",
    "城市": "city",
    "区域": "area",
    "街道": "street",
    "模糊": "isVague",
    "新地址": "isNewAddress",
}
DEFAULT_TESTED_FIELDS = ["qty"]
DEFAULT_OUTPUT_FIELDS = ["province", "city", "area", "street"]
DEFAULT_INPUT_VALUES = {
    "qty": 1, "channel": "saleStore-01", "country": "CN",
    "province": "ZJ", "city": "HZ", "area": "YH", "street": "Wenyi Rd",
    "isVague": False, "isNewAddress": False,
}
DEFAULT_EXPECTED_OUTPUT = {"province": "ZJ", "city": "HZ", "area": "YH", "street": "Wenyi Rd"}


def detect_tested_fields(prompt: str) -> list[str]:
    """从提示词里识别「本次要测的字段」，没识别到则用默认。"""
    found = [label for kw, label in FIELD_KEYWORDS.items() if kw in (prompt or "")]
    return found or DEFAULT_TESTED_FIELDS


def _mock_interface_cases(business_code: str, tested_fields: list[str]) -> list[dict]:
    """表格的入参列 = 本次要测的字段；每条用例都带这些入参，只有一个是变量。"""
    cases: list[dict] = []
    for i, field in enumerate(tested_fields, start=1):
        for scenario, override, priority in (("正向", "正常值", "P1"), ("边界", "边界值", "P2")):
            body = {f: DEFAULT_INPUT_VALUES.get(f, "") for f in tested_fields}
            body[field] = override
            expected = {
                f: (DEFAULT_EXPECTED_OUTPUT.get(f, "") if scenario == "正向" else "")
                for f in DEFAULT_OUTPUT_FIELDS
            }
            cases.append({
                "case_name": f"{business_code} {field}-{scenario}",
                "case_type": "interface",
                "api_path": "/api/address/translate",
                "method": "POST",
                "case_no": f"IF-{i:03d}{'' if scenario == '正向' else 'B'}",
                "module": "地址翻译",
                "rule_group": "全闸=true; 渠道",
                "legacy_no": "LEG-001",
                "priority": priority,
                "precondition": "通道=normal; 开关=on",
                "input_fields": list(tested_fields),
                "request_body": body,
                "output_fields": DEFAULT_OUTPUT_FIELDS,
                "expect_result": expected,
                "remark": f"Mock 接口用例-{scenario}",
            })
    return cases


def _mock_cases(business_code: str, tested_fields: list[str]) -> list[dict]:
    return _mock_interface_cases(business_code, tested_fields) + [
        {
            "case_name": f"{business_code} 采购全流程-功能用例", "case_type": "functional",
            "api_path": None, "method": None,
            "case_no": "FUNC-001", "module": "采购", "feature_point": "采购全流程",
            "precondition": "已登录且有库存权限",
            "steps": "1. 创建采购单\n2. 审核通过\n3. 执行出库",
            "expected": "库存扣减，单据状态=已出库",
            "actual": None,
            "remark": "Mock 功能用例",
        },
    ]


# --------------------------------------------------------------------------- #
# 自研 Agent 平台接入（AI探索性测试助手）
# --------------------------------------------------------------------------- #
CASE_KEY_ALIASES = {
    "case_no": ("case_no", "编号", "用例编号"),
    "case_name": ("case_name", "用例名称", "场景", "场景名称", "name", "title"),
    "case_type": ("case_type", "用例类型", "类型"),
    "module": ("module", "所属模块", "模块"),
    "feature_point": ("feature_point", "功能点"),
    "priority": ("priority", "优先级"),
    "rule_group": ("rule_group", "规则分组"),
    "legacy_no": ("legacy_no", "关联老逻辑编号"),
    "precondition": ("precondition", "前置条件", "前置条件(通道/开关)"),
    "steps": ("steps", "step", "操作步骤", "步骤"),
    "expected": ("expected", "预期结果", "预期"),
    "actual": ("actual", "实际结果"),
    "api_path": ("api_path", "接口路径", "路径", "path"),
    "method": ("method", "请求方法", "方法"),
    "input_fields": ("input_fields", "入参字段", "入参"),
    "output_fields": ("output_fields", "出参字段", "预期出参字段"),
    "request_body": ("request_body", "入参值"),
    "expect_result": ("expect_result", "预期出参值"),
}


def _pick(item: dict, key: str):
    for alias in CASE_KEY_ALIASES[key]:
        if alias in item and item[alias] not in (None, ""):
            return item[alias]
    return None


def _repair_json(text: str) -> str:
    """对常见小毛病做容错修复：尾逗号、BOM、控制字符。"""
    text = text.replace("\ufeff", "")
    text = re.sub(r",(\s*[}\]])", r"\1", text)        # 去掉 } / ] 前的多余逗号
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", text)  # 去掉非法控制字符
    return text


def _extract_json(text: str) -> dict:
    """从模型输出里取出 JSON（容忍 ```json 代码块、前后说明文字、尾逗号等小毛病）。"""
    text = (text or "").strip()
    candidates: list[str] = []
    # 1) 优先取 ```json ... ``` 代码块
    for block in re.findall(r"```(?:json)?\s*(.+?)```", text, re.S):
        candidates.append(block.strip())
    # 2) 整段文本
    candidates.append(text)
    # 3) 第一个 { 到最后一个 } 的片段
    start, end = text.find("{"), text.rfind("}")
    if start != -1 and end > start:
        candidates.append(text[start:end + 1])

    for cand in candidates:
        for attempt in (cand, _repair_json(cand)):
            try:
                obj = json.loads(attempt)
            except ValueError:
                continue
            if isinstance(obj, dict):
                return obj
    raise ValueError(f"Agent 输出不是合法 JSON: {text[:300]}")


# 每次调用都附带这段「输出格式要求」，保证 Agent 返回平台可直接解析的结构
AGENT_FORMAT_HINT = """
【输出格式要求】只输出一个 JSON（可放在 ```json 代码块内），不要输出多余解释：
{
  "business": {"business_code": "业务编码", "business_name": "业务名称", "description": "业务描述"},
  "chain": {
    "chain_name": "链路名称", "description": "链路描述",
    "nodes": [
      {"sort": 1, "description": "节点中文名", "method": "POST", "api_path": "/api/order/create",
       "request_body": {"sku": "SKU-1"}, "param_map": null},
      {"sort": 2, "description": "节点中文名", "method": "POST", "api_path": "/api/order/{order_id}/audit",
       "request_body": {"order_id": null}, "param_map": {"order_id": "prev.data.orderId"}}
    ]
  },
  "cases": [
    {"case_type": "interface", "case_name": "用例名称", "case_no": "IF-001", "module": "所属模块",
     "priority": "P1", "rule_group": "", "legacy_no": "", "precondition": "前置条件",
     "api_path": "/api/order/create", "method": "POST",
     "input_fields": ["qty", "channel"], "request_body": {"qty": 10, "channel": "normal"},
     "output_fields": ["province", "city"],
     "expect_result": {"status_code": 200, "json_path": {"data.province": "ZJ"}},
     "expected": "自然语言预期", "remark": ""},
    {"case_type": "functional", "case_name": "用例标题", "case_no": "FUNC-001", "module": "所属模块",
     "feature_point": "功能点", "priority": "P1", "precondition": "前置条件",
     "steps": "1. ...\\n2. ...", "expected": "预期结果", "actual": null}
  ]
}
硬性规则：
1) chain.nodes 按 sort 从小到大串成整条业务链路；每个节点必须有 method + api_path。
2) api_path 只写路径（不带域名），路径变量用 {name} 模板（如 /api/order/{order_id}/audit）；method 大写。
3) param_map 用来把上游返回值传给下游，保证链路能自动跑通，格式 {"下游入参字段": "取值来源"}；
   取值来源：prev.<路径>（上一步响应体）、steps[i].<路径>（第 i 个步骤，0 基）、<路径>（等价 prev）；
   路径支持 a.b、items[0].id。例：{"order_id": "prev.data.orderId"}。
4) 接口用例：case_type=interface，必须给 api_path + method + request_body + expect_result（断言）；
   input_fields 只列“本次要测的字段”，与 request_body 的键一致。
4.1) 接口用例的 request_body 必须填**具体可执行的值**（如 {"qty": 10, "order_id": "ORDER-12345"}），
   不要写 param_map 表达式（如 "prev.data.orderId"）；param_map 只用在 chain.nodes 上。
5) 功能用例：case_type=functional，必须给 feature_point(功能点) + steps + expected，且**不要**给 api_path/method/request_body/expect_result
   （它由测试同学按步骤人工执行）；precondition 写清前置条件，case_no 用 FUNC-001 起。
6) 两种用例都要生成：接口用例（可自动执行）+ 功能用例（人工执行），且都归属同一个 business_code。
7) 如果信息不足，请直接说明还缺什么，不要编造接口。
8) 用例质量：每个功能点/接口至少覆盖 正向、边界、异常（必填缺失/非法值/越界/权限/重复提交/空数据）场景；
   禁止把需求语句简单复述成一条「XX验证」用例；核心主流程标 P0。
9) expected/expect_result 必须具体可验证（明确的数值、状态、提示文案、数据变化），
   禁止「正确展示」「数据正确更新」这类模糊表述；steps 要可逐步执行并包含数据准备。
10) 文档中出现「点击图片可查看完整电子表格」等占位文字时，视为该部分信息缺失：
   在 business.description 里列出缺失项，不要凭空编造字段和规则。
"""


def _build_message(business_code: str, prompt: str, project_url: str | None = None) -> str:
    """把业务编码 + 提示词（+ 输出格式要求）拼成 Agent 的输入消息。"""
    lines = [f"business_code: {business_code}"]
    if project_url:
        lines.append(f"项目链接: {project_url}")
    lines.append(prompt or "请根据业务信息生成测试用例")
    if settings.AI_SEND_FORMAT_HINT:
        lines.append(AGENT_FORMAT_HINT)
    return "\n".join(lines)


def _agent_stream(message: str, invoke_path: str | None = None,
                  api_key: str | None = None) -> str:
    """向自研 Agent 发一条消息（POST /messages，SSE 流），返回拼接后的原始文本。

    实测（malo.vsigo.cn）：
      POST /api/v1/agents/{agent_id}/messages
      body: {"message": "...", "user_id": "..."}
      响应: text/event-stream —— token 事件里是答案增量；needs_input 表示信息不足；
            done 表示结束。
    """
    base = (settings.AI_BASE_URL or "").rstrip("/")
    if not base:
        raise ValueError("未配置 AI_BASE_URL（.env 里填 Agent 平台地址）")
    path = invoke_path or settings.AI_INVOKE_PATH or f"/api/v1/agents/{settings.AI_AGENT_CODE}/messages"
    url = base + "/" + path.lstrip("/")

    headers = {"Content-Type": "application/json", "Accept": "text/event-stream"}
    key = settings.AI_API_KEY if api_key is None else api_key
    if key:
        headers[settings.AI_AUTH_HEADER] = f"{settings.AI_AUTH_PREFIX} {key}".strip()

    body = {"message": message, "user_id": settings.AI_USER_ID or "tester"}

    resp = requests.post(url, headers=headers, json=body, stream=True, timeout=settings.AI_TIMEOUT)
    if resp.status_code != 200:
        raise ValueError(f"Agent HTTP {resp.status_code}: {resp.text[:300]}")

    tokens: list[str] = []
    needs_input = None
    for raw in resp.iter_lines(decode_unicode=True):
        if not raw:
            continue
        line = raw.strip()
        if not line.startswith("data:"):
            continue
        payload = line[5:].strip()
        if not payload or payload == "[DONE]":
            continue
        try:
            event = json.loads(payload)
        except ValueError:
            continue
        etype = event.get("type")
        if etype == "token":
            tokens.append(event.get("content", ""))
        elif etype == "needs_input":
            needs_input = event
        elif etype == "done":
            break

    answer = "".join(tokens).strip()
    if not answer and needs_input:
        raise ValueError(
            f"Agent 信息不足：{needs_input.get('question') or needs_input.get('message') or needs_input}"
        )
    return answer


def call_agent(business_code: str, prompt: str, project_url: str | None = None) -> dict:
    """调用自研 Agent 生成链路+用例，返回其最终 JSON。"""
    return _extract_json(_agent_stream(_build_message(business_code, prompt, project_url)))


def ask_agent(message: str, invoke_path: str | None = None, api_key: str | None = None) -> str:
    """向自研 Agent 发一条原始消息，返回文本（供 Agent Loop 的规划器使用）。

    invoke_path / api_key 可指定「专用规划器」（留空则用 AI_INVOKE_PATH / AI_API_KEY）。
    """
    return _agent_stream(message, invoke_path, api_key)


# 从 step 文本里尽力解析接口信息（Agent 目前把 method/path/入参 写在「操作步骤」里）
# 方法名前后可能是中文（如「调用POST /api/x」），所以不能用 \b
API_RE = re.compile(r"(?<![A-Za-z0-9_])(GET|POST|PUT|DELETE|PATCH)\s+(/[A-Za-z0-9_\-/{}.]*)")
IN_SEG_RE = re.compile(r"入参\s*[:：]?\s*([^。\n]*)")
PAIR_RE = re.compile(r"([A-Za-z_][\w.\[\]]*)\s*=\s*([^、,，;；\s]*)")
# 出参可能写作「出参 …」或「正常返回 province、city、…」，要求带枚举分隔符才算列表
OUT_PARAM_RE = re.compile(r"(?:出参|返回)\s*[:：]?\s*([^\n。;；]*[、,，][^\n。;；]*)")
# 只接受「英文标识符」形态的字段名，用来过滤掉“均有值”这类中文说明
ASCII_TOKEN_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_.\-\[\]]*$")


def _parse_step(step_text: str | None, expected_text: str | None = None) -> dict:
    """从「操作步骤 / 预期结果」里解析 方法、路径、入参键值、出参字段。

    Agent 目前把接口和入参写在 step 文本里（如「调用 POST /api/x，入参 qty=1、channel=US」），
    出参常写在 expect_result（如「出参 province、city、area、street 均有值」）。
    """
    text = f"{step_text or ''}\n{expected_text or ''}"
    if not text.strip():
        return {}

    matched = API_RE.search(text)
    method = matched.group(1) if matched else None
    api_path = matched.group(2) if matched else None

    body: dict[str, str] = {}
    for seg in IN_SEG_RE.findall(text):
        for key, val in PAIR_RE.findall(seg):
            if val:
                body[key] = val

    outputs: list[str] = []
    for seg in OUT_PARAM_RE.findall(text):
        for token in re.split(r"[、,，/\s]+", seg):
            token = token.strip()
            if ASCII_TOKEN_RE.match(token) and token not in outputs:
                outputs.append(token)

    return {
        "method": method,
        "api_path": api_path,
        "request_body": body or None,
        "output_fields": outputs or None,
    }


# 链路节点的字段别名（Agent 可能返回中文 key）
CHAIN_NODE_ALIASES = {
    "sort": ("sort", "顺序", "序号", "index", "step_no"),
    "description": ("description", "中文名", "节点名称", "名称", "desc", "name"),
    "method": ("method", "方法", "请求方法"),
    "api_path": ("api_path", "路径", "接口路径", "path", "url"),
    "request_body": ("request_body", "请求体", "入参值", "body", "params"),
    "param_map": ("param_map", "参数映射", "上下游参数映射"),
}


def _pick_alias(item: dict, aliases: tuple) -> Any:
    for alias in aliases:
        if alias in item and item[alias] not in (None, ""):
            return item[alias]
    return None


def _normalize_chain(chain) -> dict | None:
    """归一化 Agent 返回的链路（兼容中文 key）。"""
    if not isinstance(chain, dict):
        return None
    raw_nodes = chain.get("nodes") or chain.get("节点") or chain.get("node_list") or []
    nodes: list[dict] = []
    for i, node in enumerate(raw_nodes, start=1):
        if not isinstance(node, dict):
            continue
        api_path = _pick_alias(node, CHAIN_NODE_ALIASES["api_path"])
        if not api_path:
            continue
        nodes.append({
            "sort": _pick_alias(node, CHAIN_NODE_ALIASES["sort"]) or i,
            "description": _pick_alias(node, CHAIN_NODE_ALIASES["description"]),
            "method": str(_pick_alias(node, CHAIN_NODE_ALIASES["method"]) or "POST").upper(),
            "api_path": api_path,
            "request_body": _pick_alias(node, CHAIN_NODE_ALIASES["request_body"]),
            "param_map": _pick_alias(node, CHAIN_NODE_ALIASES["param_map"]),
        })
    if not nodes:
        return None
    nodes.sort(key=lambda x: x["sort"] if isinstance(x["sort"], int) else 999)
    return {
        "chain_name": chain.get("chain_name") or chain.get("链路名称") or chain.get("name"),
        "description": chain.get("description"),
        "nodes": nodes,
    }


def _chain_from_cases(business_code: str, cases: list[dict]) -> dict | None:
    """Agent 没给链路时：平台按返回的接口自动编排一条链路（补上业务-接口关联）。"""
    nodes: list[dict] = []
    seen: set[str] = set()
    for item in cases:
        if item.get("case_type") != "interface" or not item.get("api_path"):
            continue
        method = str(item.get("method") or "POST").upper()
        key = f"{method}-{item['api_path']}"
        if key in seen:
            continue
        seen.add(key)
        nodes.append({
            "sort": len(nodes) + 1,
            "description": item.get("case_name") or item.get("module"),
            "method": method,
            "api_path": item["api_path"],
            "request_body": item.get("request_body"),
            "param_map": None,
        })
    if not nodes:
        return None
    return {
        "chain_name": f"{business_code} 业务链路",
        "description": "平台根据 AI 返回的接口自动编排（如需上下游传参请补充 param_map）",
        "nodes": nodes,
    }


def normalize_payload(payload: dict, business_code: str, prompt: str = "") -> dict:
    """把 Agent 的 {business_code, case_list} 归一化成内部结构。"""
    if isinstance(payload.get("data"), dict) and ("case_list" in payload["data"] or "cases" in payload["data"]):
        payload = payload["data"]

    code = payload.get("business_code") or business_code
    case_list = payload.get("case_list") or payload.get("cases") or []
    business = payload.get("business") or {
        "business_code": code,
        "business_name": payload.get("business_name") or code,
        "description": payload.get("description"),
    }

    cases: list[dict] = []
    for item in case_list:
        if not isinstance(item, dict):
            continue

        # 步骤：可能是 str 或 list
        steps_raw = _pick(item, "steps")
        if isinstance(steps_raw, list):
            steps_raw = "\n".join(str(x) for x in steps_raw)

        # 预期：可能是自然语言字符串（放到 expected），也可能是断言 dict（放到 expect_result）
        raw_expect = _pick(item, "expect_result")
        if isinstance(raw_expect, dict):
            expected_text, expect_dict = _pick(item, "expected"), raw_expect
        else:
            expected_text = _pick(item, "expected") or (str(raw_expect) if raw_expect else None)
            expect_dict = None

        ctype = _pick(item, "case_type")
        explicit_path = _pick(item, "api_path")
        if ctype is None:
            parsed_for_type = _parse_step(steps_raw, expected_text)
            ctype = "interface" if (explicit_path or parsed_for_type.get("api_path")) else "functional"

        if ctype == "interface":
            # 从步骤里解析接口信息（Agent 可能把 method/path/入参 写在步骤文字中）
            parsed = _parse_step(steps_raw, expected_text)
            api_path = explicit_path or parsed.get("api_path")
            method = _pick(item, "method") or parsed.get("method")
            request_body = _pick(item, "request_body") or parsed.get("request_body")
            output_fields = _pick(item, "output_fields") or parsed.get("output_fields")
            input_fields = _pick(item, "input_fields") or (
                list(request_body.keys()) if isinstance(request_body, dict) else None
            )
        else:
            # 功能用例：人工执行，不参与自动执行，不塞接口字段（只保留显式给的）
            api_path = explicit_path
            method = _pick(item, "method")
            request_body = _pick(item, "request_body")
            input_fields = _pick(item, "input_fields")
            output_fields = _pick(item, "output_fields")

        cases.append({
            "case_name": _pick(item, "case_name") or "未命名用例",
            "case_type": ctype,
            "api_path": api_path,
            "method": method,
            "case_no": _pick(item, "case_no"),
            "module": _pick(item, "module"),
            "feature_point": _pick(item, "feature_point"),
            "priority": _pick(item, "priority"),
            "rule_group": _pick(item, "rule_group"),
            "legacy_no": _pick(item, "legacy_no"),
            "precondition": _pick(item, "precondition"),
            "steps": steps_raw,
            "expected": expected_text,
            "actual": _pick(item, "actual"),
            "input_fields": input_fields,
            "output_fields": output_fields,
            "request_body": request_body,
            "expect_result": expect_dict,
        })

    tested: list[str] = []
    for c in cases:
        for f in (c.get("input_fields") or []):
            if f not in tested:
                tested.append(f)

    # 链路：优先用 Agent 返回的；没有再按接口用例自动编排，保证业务-接口链路完整
    raw_chain = payload.get("chain") or payload.get("链路") or payload.get("链路信息")
    chain = _normalize_chain(raw_chain) or _chain_from_cases(code, cases)

    return {
        "intent": "generate",
        "business": business,
        "business_code": code,
        "prompt": prompt,
        "tested_fields": tested,
        "chain": chain,
        "cases": cases,
    }


def generate_chain_and_cases(business_code: str, prompt: str, project_url: str | None = None) -> AiResult:
    """统一入口：按 settings.AI_MODE 选择 Mock 或自研 Agent。

    Mode=agent  -> HTTP 调用 Agent（AI探索性测试助手）并归一化；
    Mode=mock   -> 本地 Mock（默认）。
    """
    if (settings.AI_MODE or "mock").strip().lower() == "agent":
        payload = call_agent(business_code, prompt, project_url)
        raw = normalize_payload(payload, business_code, prompt)
        return AiResult(intent="generate", model_name=settings.AI_AGENT_CODE or "agent", raw=raw)

    if any(k in (prompt or "") for k in INSPECT_KEYWORDS):
        return AiResult(
            intent="inspect",
            model_name=MODEL_NAME,
            raw={
                "intent": "inspect",
                "change_detail": [{"api": "POST-/api/purchase/create", "change": "新增 qty 字段校验"}],
                "affected_api_list": ["POST-/api/purchase/create"],
                "note": "巡检分支为占位 Mock，飞书文档对比将在后续步骤实现",
            },
        )
    return AiResult(
        intent="generate",
        model_name=MODEL_NAME,
        raw={
            "intent": "generate",
            "business": {
                "business_code": business_code,
                "business_name": "采购全流程",
                "description": "采购 -> 审核 -> 出库（Mock 生成）",
            },
            "business_code": business_code,
            "prompt": prompt,
            "project_url": project_url,
            "tested_fields": detect_tested_fields(prompt),
            "chain": _mock_chain(business_code),
            "cases": _mock_cases(business_code, detect_tested_fields(prompt)),
        },
    )


# --------------------------------------------------------------------------- #
# 文档变更识别（Mock）：接口唯一标识 = METHOD-path
# --------------------------------------------------------------------------- #
def _parse_interfaces(text: str) -> dict[str, str]:
    """把文档内容解析成 {METHOD-path: 原行}；约定每行形如 `POST /api/x {...}`。"""
    out: dict[str, str] = {}
    for line in (text or "").splitlines():
        line = line.strip()
        if not line:
            continue
        parts = line.split()
        if len(parts) >= 2 and re.fullmatch(r"[A-Za-z]+", parts[0]) and parts[1].startswith("/"):
            out[f"{parts[0].upper()}-{parts[1]}"] = line
    return out


def analyze_doc_change(business_code: str, old_content: str, new_content: str) -> dict:
    """对比新旧文档，输出 change_detail 与 affected_api_list（method-path 数组）。"""
    old = _parse_interfaces(old_content)
    new = _parse_interfaces(new_content)
    added = [k for k in new if k not in old]
    removed = [k for k in old if k not in new]
    changed = [k for k in new if k in old and new[k] != old[k]]

    detail: list[dict] = []
    detail += [{"api": k, "type": "新增接口", "new": new[k]} for k in added]
    detail += [{"api": k, "type": "删除接口", "old": old[k]} for k in removed]
    detail += [{"api": k, "type": "接口变更(入参/出参变化)", "old": old[k], "new": new[k]} for k in changed]
    return {"change_detail": detail, "affected_api_list": added + removed + changed}


def regenerate_chain(business_code: str) -> dict:
    """按业务编码重新生成整条链路（Mock）。"""
    return _mock_chain(business_code)


def regenerate_node(business_code: str, api_path: str, method: str | None) -> dict:
    """重新生成单个受影响节点（Mock）。"""
    return {
        "api_path": api_path,
        "method": (method or "POST").upper(),
        "request_body": {"_ai_regenerated": True, "api": api_path},
        "param_map": None,
        "description": f"AI更新: {api_path}",
    }


def regenerate_case(business_code: str, case: dict) -> dict:
    """重新生成单条用例的内容（Mock），保持 case_type 与 api_path 不变。"""
    body = dict(case.get("request_body") or {})
    body["_ai_regenerated"] = True
    return {
        "case_name": case.get("case_name"),
        "case_type": case.get("case_type", "interface"),
        "api_path": case.get("api_path"),
        "method": case.get("method"),
        "request_body": body,
        "expect_result": case.get("expect_result"),
        "remark": "AI更新",
    }
