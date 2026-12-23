# -*- coding: utf-8 -*-
"""测试助手（对话）：多轮会话，可追问（如「寄样那块具体缺哪些」「按 P0 重列」）。

复用 Agent Loop：同一会话内的问答会作为"会话历史"带入下一轮，规划器据此续着答。
"""
import streamlit as st

from frontend.common import page_header


def render_chat(client) -> None:
    page_header("测试助手（对话）", back=False)
    st.caption("多轮对话：取业务知识(产品经理) + 读已测用例(回归脚本) + 平台工具。可追问，"
               "如「根据我批发批退回归脚本，看一下我哪里漏测了」→「寄样那块具体缺哪些」→「按 P0 重列」。")
    st.session_state.setdefault("chat_sid", None)

    with st.expander("设置 / 历史会话", expanded=False):
        c1, c2 = st.columns([3, 2])
        ns = c1.multiselect("工具命名空间", _namespaces(client), default=["pfpt", "pm"], key="chat_ns")
        aw = c2.checkbox("允许写/链路工具（会真实造数）", value=False, key="chat_write")
        st.markdown("**历史会话**")
        if st.button("＋ 新建会话", key="chat_new"):
            st.session_state["chat_sid"] = None
            st.rerun()
        sessions = client.get("/agent/sessions").get("data") or []
        if not sessions:
            st.caption("暂无历史会话")
        cols = st.columns(3)
        for i, s in enumerate(sessions[:15]):
            if cols[i % 3].button(f"{s['session_id']}（{s['turns']}轮）", key=f"cs_{s['session_id']}"):
                st.session_state["chat_sid"] = s["session_id"]
                st.rerun()

    sid = st.session_state.get("chat_sid")
    st.caption(f"当前会话：`{sid}`" if sid else "当前：**新会话**（发送后自动创建并记住）")

    turns = client.get(f"/agent/sessions/{sid}/turns").get("data") if sid else []
    if not sid and not turns:
        st.info("直接在下边输入开始，例如：根据我批发批退回归脚本，看一下我哪里漏测了")
    for t in turns:
        if t.get("message"):
            with st.chat_message("user"):
                st.write(t["message"])
        with st.chat_message("assistant"):
            st.markdown(t.get("final") or "（无内容）")
            if t.get("task_id"):
                st.caption(f"task #{t['task_id']} · {t.get('status')}")

    msg = st.chat_input("输入问题 / 指令…")
    if msg:
        payload = {"message": msg, "allow_write": bool(aw), "namespaces": ns or None}
        if sid:
            payload["session_id"] = sid
        with st.spinner("思考中…（会调用产品经理，可能几分钟，请勿关闭页面）"):
            res = client.post("/agent/chat", json=payload, timeout=1800)
        data = res.get("data") or {}
        if data.get("session_id"):
            st.session_state["chat_sid"] = data["session_id"]
        st.rerun()


def _namespaces(client) -> list:
    metas = client.get("/tools").get("data") or []
    seen: list = []
    for m in metas:
        ns = m.get("namespace")
        if ns and ns not in seen:
            seen.append(ns)
    return seen or ["pfpt", "marketing", "pm"]
