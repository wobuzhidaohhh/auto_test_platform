# -*- coding: utf-8 -*-
"""Agent Loop 接口（平台内自主探索：取知识→选工具→跑→看结果→再决策）。

- POST /api/v1/agent/run   跑一次探索循环；轨迹落 task_record(task_type="agent")
"""
import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.crud import task as task_crud
from app.db.session import get_db
from app.schemas.agent import AgentRunIn, ChatIn, GapAnalysisIn, GapTestIn
from app.schemas.common import fail, ok
from app.services import agent_loop
from app.services.tools import (  # noqa: F401  确保工具已注册
    knowledge_tools,
    marketing_chain_tools,
    marketing_read_tools,
    marketing_tools,
    marketing_write_tools,
    pfpt_flow_tools,
    pfpt_return_tools,
    pfpt_sales_tools,
    pfpt_tools,
)

router = APIRouter(tags=["agent 自主探索"])


@router.post("/agent/run", summary="自主探索(Agent Loop)")
def agent_run(payload: AgentRunIn, db: Session = Depends(get_db)):
    record = agent_loop.run_agent(
        db, payload.goal, max_steps=payload.max_steps, allow_write=payload.allow_write,
        namespaces=payload.namespaces, env_id=payload.env_id, create_user=payload.create_user,
    )
    report = record.report or {}
    return ok({
        "task_id": record.id,
        "status": record.status,
        "final": record.ai_analysis,
        "steps": report.get("steps") or [],
        "run_log": record.run_log,
    })


@router.post("/agent/gap-analysis", summary="漏测分析(一键：业务要求 vs 已测用例 → 找漏测)")
def agent_gap_analysis(payload: GapAnalysisIn, db: Session = Depends(get_db)):
    record = agent_loop.run_gap_analysis(
        db, business=payload.business, focus=payload.focus, max_steps=payload.max_steps,
        namespaces=payload.namespaces, env_id=payload.env_id, create_user=payload.create_user,
    )
    report = record.report or {}
    return ok({
        "task_id": record.id,
        "status": record.status,
        "final": record.ai_analysis,
        "steps": report.get("steps") or [],
        "run_log": record.run_log,
    })


# --------------------------------------------------------------------------- #
# 对话式（多轮会话）：可追问
# --------------------------------------------------------------------------- #
def _prior_text(turns) -> str:
    """把之前轮次（用户问 + 助手答）拼成给规划器的"会话历史"。"""
    if not turns:
        return ""
    lines = ["【会话历史（之前的问答，供参考）】"]
    for t in turns[-6:]:
        r = t.report or {}
        msg = (r.get("message") or "").strip()
        ans = (t.ai_analysis or r.get("final") or "").strip()
        if msg:
            lines.append(f"用户：{msg}")
        if ans:
            lines.append(f"助手：{ans[:1500]}{'…（略）' if len(ans) > 1500 else ''}")
    return "\n".join(lines)


@router.post("/agent/chat", summary="对话式探索/分析(多轮，可追问)")
def agent_chat(payload: ChatIn, db: Session = Depends(get_db)):
    sid = payload.session_id or uuid.uuid4().hex[:12]
    prior = _prior_text(task_crud.list_turns(db, sid))
    goal = (prior + "\n\n【本轮用户消息】\n" + payload.message) if prior else payload.message
    record = agent_loop.run_agent(
        db, goal, max_steps=payload.max_steps, allow_write=payload.allow_write,
        namespaces=payload.namespaces or ["pfpt", "pm"], create_user=payload.create_user,
        data_limit=30000, session_id=sid, user_message=payload.message,
    )
    report = record.report or {}
    return ok({"session_id": sid, "task_id": record.id, "status": record.status,
               "final": record.ai_analysis, "steps": report.get("steps") or [],
               "run_log": record.run_log})


@router.get("/agent/sessions", summary="对话会话列表")
def agent_sessions(db: Session = Depends(get_db)):
    return ok(task_crud.list_sessions(db))


@router.get("/agent/sessions/{session_id}/turns", summary="某会话的轮次(问答)")
def agent_session_turns(session_id: str, db: Session = Depends(get_db)):
    turns = task_crud.list_turns(db, session_id)
    return ok([{
        "task_id": t.id,
        "status": t.status,
        "message": (t.report or {}).get("message"),
        "final": t.ai_analysis or (t.report or {}).get("final"),
        "create_time": t.start_time.isoformat() if t.start_time else None,
    } for t in turns])


@router.post("/agent/gap-test", summary="按漏测清单执行自动测试(能测的测、不能测的出手测清单)")
def agent_gap_test(payload: GapTestIn, db: Session = Depends(get_db)):
    src = task_crud.get(db, payload.source_task_id)
    if not src:
        raise HTTPException(status_code=404, detail=f"源漏测任务不存在: id={payload.source_task_id}")
    gap = (src.ai_analysis or (src.report or {}).get("final") or "").strip()
    if not gap:
        return fail("该任务没有漏测报告内容，无法自动测试", code=400)
    record = agent_loop.run_gap_test(
        db, gap_report=gap, source_task_id=payload.source_task_id, max_steps=payload.max_steps,
        namespaces=payload.namespaces, env_id=payload.env_id, create_user=payload.create_user,
    )
    report = record.report or {}
    return ok({
        "task_id": record.id,
        "status": record.status,
        "final": record.ai_analysis,
        "steps": report.get("steps") or [],
        "run_log": record.run_log,
    })
