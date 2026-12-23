# -*- coding: utf-8 -*-
"""Agent Loop（路线乙）：平台内自主探索循环 —— 取知识→选工具→执行→看结果→再决策。

规划器（「大脑」）二选一，由 settings.AI_MODE 决定：
- mock ：脚本化规划（离线自测用）
- agent：复用自研 Agent（POST /messages）当规划器，要求其输出 JSON 决策

每步决策形如：
  {"thought":"...", "tool":"<工具名>", "arguments":{...}}   继续调用
  {"thought":"...", "final":"<报告/结论>"}                   结束

循环全程只用本平台工具（registry），并把轨迹落 task_record(task_type="agent")。
"""
from __future__ import annotations

import json
import re
import time
from datetime import datetime

from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models.task import TaskRecord
from app.services import ai_client
from app.services.tools import registry
from app.services.tools.contract import ToolContext

MAX_DATA_SUMMARY = 800
MAX_HISTORY_ITEMS = 20

_MOCK_SCRIPT = [
    {"thought": "先获取推广渠道，确认渠道基础数据可读。",
     "tool": "marketing.list_channels", "arguments": {}},
    {"thought": "再查库存，确认商品库存可读。",
     "tool": "marketing.get_stock", "arguments": {}},
]
_MOCK_FINAL = "Mock 探索完成：渠道枚举与库存均可正常读取。"

PLANNER_PROMPT = """你是「测试执行规划器」。你**不执行任何操作，也不要使用你自己环境里的任何工具**；
你只负责从下面的「平台工具清单」里挑选下一步要调用的工具，并输出一个 JSON。工具由平台替你调用。

【测试目标】
{goal}

【平台工具清单】（tool 必须原样使用 name；arguments 必须是合法 JSON 对象，键与 properties 一致）
{tools}

【已执行步骤与结果】
{history}

【硬性要求】
1) 每轮只输出下面二者之一，不要输出其它解释/抱歉语：
   · 继续调用工具：一个 JSON 对象 {{"thought":"一句话推理","tool":"<工具名>","arguments":{{...}}}}
   · 结束：直接输出「测试报告」纯文本（**推荐以【测试报告】开头，不要包成 JSON**，避免长文本转义出错）
2) 不要调用你自己的工具，不要请求授权，不要说明你想用清单外的能力；直接从上面的清单里选一个。
3) 工具粒度：能用细粒度/只读工具验证的，优先细粒度；**只有目标明确要求「整个流程/整链」时，才用链路(chain)工具**。
4) 若信息已足够，直接输出测试报告（见下方要求）。

【最终报告要求（当输出 final 时）】
final 必须是一份「测试报告」，包含三部分：
1) 概览：测试目标、执行过的关键步骤、总体结论（通过 / 失败 / 未覆盖）。
2) 失败明细（有失败时必须给出）：逐条列出每个失败步骤——
   · 步骤/工具（tool）
   · 入参：该步的 arguments（原样）
   · 出参：响应/错误（err、http、code）
   · 可能原因（简短，如：接口异常/参数不合法/数据未就绪/环境或权限问题/断言值不符），便于测试同学复现、开发同学排查
3) 建议：下一步 / 需人工确认项。
（若全部通过，也简要说明已验证通过的项。）

【输出示例】
{{"thought":"先确认渠道基础数据","tool":"marketing.list_channels","arguments":{{}}}}
"""


def _summarize(data, limit: int = MAX_DATA_SUMMARY) -> str:
    if data is None:
        return ""
    try:
        text = json.dumps(data, ensure_ascii=False)
    except (TypeError, ValueError):
        text = str(data)
    return text[:limit] + ("...(截断)" if len(text) > limit else "")


STORE_DATA_LIMIT = 3000   # 落库时每步 data_summary 的裁剪上限（喂给 AI 的仍用大 limit）


def _trim_steps(steps: list[dict]) -> list[dict]:
    """落库前裁剪：把每步 data_summary 截短、steps_trace 限量，避免报告过大（如漏测分析）撑爆写库。"""
    out: list[dict] = []
    for s in steps:
        d = dict(s)
        ds = d.get("data_summary")
        if isinstance(ds, str) and len(ds) > STORE_DATA_LIMIT:
            d["data_summary"] = ds[:STORE_DATA_LIMIT] + "...(截断)"
        tr = d.get("steps_trace")
        if isinstance(tr, list) and len(tr) > 50:
            d["steps_trace"] = tr[:50]
        out.append(d)
    return out


def _persist(db: Session, record: TaskRecord, *, status: str, ai_analysis: str | None,
             report: dict, run_log: str, end_time, attempts: int = 3) -> None:
    """收尾写库：连接可能因长任务空闲被 MySQL 断开（server has gone away），这里回滚后用新连接重试。"""
    values = {"status": status, "ai_analysis": ai_analysis, "report": report,
              "run_log": run_log, "end_time": end_time}
    last: Exception | None = None
    for attempt in range(attempts):
        for key, val in values.items():
            setattr(record, key, val)          # 回滚会丢改动，每次重试前重新赋值
        try:
            db.commit()
            db.refresh(record)
            return
        except Exception as exc:  # noqa: BLE001
            last = exc
            db.rollback()                       # 释放坏连接；下次取连接会 ping 并重连
            time.sleep(0.8)
    raise last if last else RuntimeError("持久化失败")


def _render_history(steps: list[dict]) -> str:
    if not steps:
        return "（暂无）"
    lines: list[str] = []
    for s in steps[-MAX_HISTORY_ITEMS:]:
        if s.get("type") == "final":
            lines.append(f"- [结束] {s.get('final')}")
            continue
        lines.append(f"- 步{s.get('step')} 调用 {s.get('tool')} 参数={s.get('arguments')} "
                     f"-> ok={s.get('ok')} http={s.get('http')} code={s.get('code')} "
                     f"key={s.get('key')} err={s.get('error')}")
        if s.get("data_summary"):
            lines.append(f"    data: {s['data_summary']}")
        for sub in (s.get("steps_trace") or []):
            flag = "OK" if sub.get("ok") else "FAIL"
            lines.append(f"    子步[{flag}] {sub.get('tool')} key={sub.get('key')}")
    return "\n".join(lines)


def plan_next(goal: str, tools_manifest: list[dict], steps: list[dict]) -> dict:
    """返回下一步决策：{"tool","arguments"} 继续，或 {"final"} 结束。"""
    mode = (settings.AI_MODE or "mock").strip().lower()
    if mode != "agent":
        executed = sum(1 for s in steps if s.get("type") == "tool")
        if executed < len(_MOCK_SCRIPT):
            return dict(_MOCK_SCRIPT[executed])
        return {"thought": "信息已足够", "final": _MOCK_FINAL}

    tools_brief = [{"name": m["name"], "description": m["description"],
                    "read_only": m["read_only"], "input_schema": m["input_schema"]}
                   for m in tools_manifest]
    prompt = PLANNER_PROMPT.format(goal=goal,
                                   tools=json.dumps(tools_brief, ensure_ascii=False),
                                   history=_render_history(steps))
    answer = ai_client.ask_agent(prompt,
                                 invoke_path=(settings.AGENT_PLANNER_INVOKE_PATH or None),
                                 api_key=(settings.AGENT_PLANNER_API_KEY or None))
    text = (answer or "").strip()
    # 约定：继续调用=JSON {"tool":...}；结束=可直接输出「测试报告」纯文本（或 JSON {"final":...}）
    if not text.startswith("{"):
        return {"thought": "规划器输出纯文本报告", "final": text}
    try:
        decision = ai_client._extract_json(text)
    except Exception:  # noqa: BLE001  长文本 JSON 转义易出错：退化为「整体当报告」
        return {"thought": "规划器 JSON 解析失败，按报告处理", "final": text}
    if isinstance(decision, dict) and (decision.get("tool") or decision.get("final")):
        return decision
    return {"thought": "规划器输出非工具决策", "final": text}


def run_agent(
    db: Session,
    goal: str,
    *,
    max_steps: int = 8,
    allow_write: bool = False,
    namespaces: list[str] | None = None,
    env_id: int | None = None,
    create_user: str | None = None,
    data_limit: int = MAX_DATA_SUMMARY,
    session_id: str | None = None,
    user_message: str | None = None,
) -> TaskRecord:
    """跑一次自主探索循环，返回 TaskRecord（task_type=agent，report 内含完整轨迹）。"""
    record = TaskRecord(task_type="agent", rel_id=0, env_id=env_id, status="执行中",
                        start_time=datetime.now(), session_id=session_id)
    db.add(record)
    db.commit()
    db.refresh(record)

    steps: list[dict] = []
    final: str | None = None
    manifest = [m for m in registry.list_manifests()
                if (allow_write or m["read_only"]) and (not namespaces or m["namespace"] in namespaces)]
    allowed = {m["name"] for m in manifest}

    try:
        for i in range(1, max_steps + 1):
            decision = plan_next(goal, manifest, steps)
            if decision.get("final"):
                final = str(decision.get("final"))
                steps.append({"step": i, "type": "final", "thought": decision.get("thought"),
                              "final": final})
                break
            name = decision.get("tool")
            args = decision.get("arguments") or {}
            if name not in allowed:
                raise ValueError(f"规划器选择了不可用/越权工具: {name}")
            result = registry.invoke(name, args, ToolContext(
                env_id=env_id, user=create_user,
                meta={"conversation_id": f"agent-run-{record.id}",
                      "conversation_scope": "conversation"},
            ))
            envelope = result.to_dict()
            steps.append({
                "step": i, "type": "tool", "thought": decision.get("thought"),
                "tool": name, "arguments": args, "ok": result.ok,
                "http": envelope.get("http"), "code": envelope.get("code"),
                "key": envelope.get("key"), "error": envelope.get("error"),
                "elapsed_ms": envelope.get("elapsed_ms"),
                "data_summary": _summarize(envelope.get("data"), data_limit),
                "steps_trace": envelope.get("steps") or [],
            })
        else:
            final = "达到最大步数上限（max_steps）仍未收敛。"

        failures = [{"step": s.get("step"), "tool": s.get("tool"), "arguments": s.get("arguments"),
                     "error": s.get("error"), "http": s.get("http"), "code": s.get("code"),
                     "key": s.get("key")}
                    for s in steps if s.get("type") == "tool" and not s.get("ok")]
        status = "成功" if final else "失败"
        report = {"goal": goal, "session_id": session_id, "message": user_message,
                  "max_steps": max_steps, "allow_write": allow_write,
                  "steps": _trim_steps(steps), "failures": failures, "final": final}
        run_log = _render_log(goal, steps)
    except Exception as exc:  # noqa: BLE001  循环异常统一收敛为失败留痕
        status = "失败"
        final = None
        run_log = f"Agent Loop 异常: {type(exc).__name__}: {exc}"
        report = {"goal": goal, "session_id": session_id, "message": user_message,
                  "max_steps": max_steps, "allow_write": allow_write,
                  "steps": _trim_steps(steps), "error": f"{type(exc).__name__}: {exc}"}

    _persist(db, record, status=status, ai_analysis=final, report=report,
             run_log=run_log, end_time=datetime.now())
    return record


# --------------------------------------------------------------------------- #
# 漏测分析（一键）：产品经理(业务应测) × 回归用例清单(已测) → 找未覆盖
# --------------------------------------------------------------------------- #
GAP_GOAL_TEMPLATE = """【任务：漏测分析（只做分析，禁止任何写操作）】
业务/项目：{business}
{focus}请务必按顺序使用平台工具完成，并最终给出报告：
1) 先调用 pm.ask_product_manager，获取该业务的【业务流程、关键业务规则、状态流转、接口清单】。
2) 再调用 pfpt.list_cases，读取"我【已经写好的回归用例清单】"。
3) 逐条比对：把业务要求（规则/状态/接口/边界）与已测用例对齐，指出哪些【已覆盖】、哪些【未覆盖(漏测)】。
4) 最后输出一份「漏测分析报告」（纯文本，以【漏测分析报告】开头），包含：
   一、已覆盖概览（覆盖了哪些模块/规则/状态/接口）
   二、漏测清单：逐条列出——【模块/规则或接口】+【判定为漏测的理由】+【建议补充的用例（尽量具体：前置/步骤/入参/预期）】
   三、优先级建议（P0/P1/P2）与下一步
注意：信息不足就在报告里说明缺什么；不要编造接口；不要执行任何写操作。
"""


def run_gap_analysis(
    db: Session,
    *,
    business: str = "批发批退(pfpt)",
    focus: str | None = None,
    max_steps: int = 10,
    namespaces: list[str] | None = None,
    env_id: int | None = None,
    create_user: str | None = None,
) -> TaskRecord:
    """一键漏测分析：取业务知识 + 读已测用例 → 输出漏测报告（只读）。"""
    focus_line = f"重点关注：{focus}\n" if focus else ""
    goal = GAP_GOAL_TEMPLATE.format(business=business, focus=focus_line)
    record = run_agent(
        db, goal, max_steps=max_steps, allow_write=False,
        namespaces=namespaces or ["pfpt", "pm"], env_id=env_id, create_user=create_user,
        data_limit=30000,   # 分析型任务：把完整用例清单/业务知识带进上下文，不截断
    )
    return _finalize_gap(db, record)


# --------------------------------------------------------------------------- #
# 按漏测清单执行自动测试：能测的真跑（记录入参/出参），不能测的出"待手测清单"
# --------------------------------------------------------------------------- #
GAP_TEST_TEMPLATE = """【任务：按漏测清单执行自动测试（能自动测的尽量测，不能测的列清单）】
下面是漏测分析报告（来自任务 #{task_id}）：
------------
{gap_report}
------------
请这样做：
1) 逐条看"漏测清单"里的每一项，判断它【能否用平台现有工具自动测】：
   能造数 / 能调接口 / 能读状态 → 视为"能自动测"；缺接口/缺文档/需特定人工数据/需人眼判断 → "不能自动测"。
2) 对【能自动测】的项：真的调用相应工具执行（会有写操作、会造数），
   逐项记录：用了哪些工具、关键【入参】、【出参】、以及判定（通过/失败/存疑），并尽量做前后对比（如库存）。
3) 对【不能自动测】的项：整理为"待人工测试清单"。
4) 最后只输出一份报告（纯文本，以【自动测试结果】开头），严格分两部分：
   一、已自动测试（逐条：漏测项 / 用了哪些工具 / 入参 / 出参 / 判定；有失败要写明现象与可能原因）
   二、待人工测试清单（逐条：漏测项 / 为什么不能自动测 / 建议的手工测试步骤与预期）
注意：能测的尽量测；信息不足不要编造接口；不要重复已测过的同一项。
"""


def run_gap_test(
    db: Session,
    *,
    gap_report: str,
    source_task_id: int | None = None,
    max_steps: int = 15,
    namespaces: list[str] | None = None,
    env_id: int | None = None,
    create_user: str | None = None,
) -> TaskRecord:
    """按漏测清单自动测：允许写操作(会造数)，输出「已自动测试」+「待人工测试」两部分。"""
    goal = GAP_TEST_TEMPLATE.format(gap_report=(gap_report or "")[:20000], task_id=source_task_id or "-")
    record = run_agent(
        db, goal, max_steps=max_steps, allow_write=True,
        namespaces=namespaces or ["pfpt"], env_id=env_id, create_user=create_user,
        data_limit=8000,
    )
    return _finalize_gap(db, record)


# --------------------------------------------------------------------------- #
# 接口真实性核对（平台自动）：报告里的接口路径必须能在"真实接口登记表"里对上
# --------------------------------------------------------------------------- #
_PATH_CAND = re.compile(r"/[A-Za-z0-9_\-/{}.]+")
_FILE_EXT = (".md", ".html", ".json", ".py", ".txt", ".xlsx", ".log")


def _pfpt_whitelist() -> set[str]:
    """pfpt 真实接口登记表里的所有路径（作为"接口是否存在"的事实基准）。"""
    from app.core.config import settings
    path = (settings.PFPT_AUTOTEST_PATH or "").strip()
    if not path:
        return set()
    import sys
    if path not in sys.path:
        sys.path.insert(0, path)
    from pfpt import settings as PC
    return {v[1] for v in PC.ENDPOINTS.values()}


def _extract_paths(text: str) -> list[str]:
    out: list[str] = []
    for m in _PATH_CAND.findall(text or ""):
        p = m.rstrip(".,;:)】）`\"'")
        segs = [s for s in p.strip("/").split("/") if s]
        if len(segs) < 2 or p.endswith(_FILE_EXT):
            continue
        if p not in out:
            out.append(p)
    return out


def _path_known(cand: str, whitelist: set[str]) -> bool:
    c = "/" + cand.strip("/")
    for rp in whitelist:
        r = "/" + str(rp).strip("/")
        if c == r or c.endswith(r) or r.endswith(c):
            return True
    return False


def _annotate_interfaces(final: str, whitelist: set[str]) -> tuple[str, list[str], list[str]]:
    paths = _extract_paths(final)
    known = [p for p in paths if _path_known(p, whitelist)]
    unknown = [p for p in paths if not _path_known(p, whitelist)]
    if not paths:
        return final, known, unknown
    lines = [
        "", "---", "## 接口真实性核对（平台自动）",
        f"- 已登记接口（与工具清单核对通过）：{len(known)} 个",
        f"- **未核实路径（未登记/疑似不存在，不可自动测）**：{len(unknown)} 个",
    ]
    lines += [f"  - `{p}`" for p in unknown]
    lines.append("> 说明：以上『未核实』项为 AI 推测或未登记路径；确认存在前**不要纳入自动测试**，先人工核实接口/文档。")
    return final + "\n".join(lines), known, unknown


def _finalize_gap(db: Session, record: TaskRecord) -> TaskRecord:
    """报告收尾：做接口白名单核对，把未登记路径标注出来并落库。"""
    try:
        whitelist = _pfpt_whitelist()
    except Exception:  # noqa: BLE001  拿不到登记表就不核对，不影响主流程
        return record
    final = record.ai_analysis or ""
    if not whitelist or not final.strip():
        return record
    annotated, known, unknown = _annotate_interfaces(final, whitelist)
    rep = dict(record.report or {})
    rep["known_paths"] = known
    rep["unverified_paths"] = unknown
    run_log = (record.run_log or "") + f"\n[接口核对] 已登记={len(known)} 未核实={len(unknown)}"
    _persist(db, record, status=record.status, ai_analysis=annotated, report=rep,
             run_log=run_log, end_time=record.end_time or datetime.now())
    return record


def _render_log(goal: str, steps: list[dict]) -> str:
    lines = [f"[目标] {goal}"]
    for s in steps:
        if s.get("type") == "final":
            lines.append(f"[结束] {s.get('final')}（推理：{s.get('thought')}）")
        else:
            flag = "OK" if s.get("ok") else "FAIL"
            lines.append(f"[{s.get('step')}] {s.get('tool')} 参数={s.get('arguments')} -> {flag}"
                         f" key={s.get('key')} err={s.get('error')}")
    return "\n".join(lines)
