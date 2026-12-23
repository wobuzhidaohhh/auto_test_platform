# -*- coding: utf-8 -*-
"""自主探索（Agent Loop）：输入测试目标 → AI 自己取知识/选工具/执行 → 测试报告；支持下载。

数据来自：POST /agent/run（同步返回 status/task_id/final/steps）。完整记录在「执行记录」。
"""
import json

import streamlit as st

from frontend.common import page_header


def render_explore(client) -> None:
    page_header("自主探索测试（Agent Loop）", back=False)
    st.caption("循环：取知识 → 选工具 → 执行 → 看结果 → 再决策；全程用平台工具，结果写入「执行记录」。")

    ns_options = _namespaces(client)
    c1, c2, c3 = st.columns([3, 2, 1])
    default_ns = [n for n in ("pfpt", "pm") if n in ns_options] or ns_options[:1]
    ns_pick = c1.multiselect("工具命名空间（不选=全部）", ns_options, default=default_ns, key="ex_ns")
    allow_write = c2.checkbox("允许写/链路工具（会真实造数）", value=True, key="ex_write")
    max_steps = c3.number_input("最大步数", min_value=1, max_value=30, value=8, key="ex_steps")

    goal = st.text_area("测试目标", key="ex_goal", height=90,
                        placeholder="例如：帮我测试一下批发单提交后是否扣库存，就批发一个就行")

    if st.button("开始探索", type="primary", key="ex_run"):
        if not (goal or "").strip():
            st.warning("请先填写测试目标")
        else:
            with st.spinner("AI 正在探索测试…（可能数十秒到数分钟，请勿关闭页面）"):
                res = client.post("/agent/run", json={
                    "goal": goal.strip(), "max_steps": int(max_steps),
                    "allow_write": bool(allow_write),
                    "namespaces": ns_pick or None,
                }, timeout=1800)
            st.session_state["explore_result"] = res

    _render_result(st.session_state.get("explore_result"), prefix="ex")

    st.divider()
    with st.expander("漏测分析（一键）—— 用产品经理的业务要求，检查回归脚本漏测了什么"):
        st.caption("流程：取业务知识(产品经理) + 读已测用例(回归脚本) → 逐条比对 → 漏测报告。**只读，不造数**。")
        gb = st.text_input("要分析的业务/项目", value="批发批退(pfpt)", key="gap_biz")
        gf = st.text_input("重点关注（可选）", placeholder="如：寄样与库存联动 / 审批状态流转", key="gap_focus")
        if st.button("开始漏测分析", type="primary", key="gap_run"):
            with st.spinner("分析中…（会调用产品经理，可能几分钟，请勿关闭页面）"):
                res = client.post("/agent/gap-analysis", json={
                    "business": gb.strip() or "批发批退(pfpt)",
                    "focus": (gf.strip() or None),
                }, timeout=1800)
            st.session_state["gap_result"] = res
        _render_result(st.session_state.get("gap_result"), prefix="gap")

        gap_task = ((st.session_state.get("gap_result") or {}).get("data") or {}).get("task_id")
        if gap_task:
            st.caption("⚠️ 自动测试会有写操作、**真实造数**（测试环境）；能测的会真跑并记录入参/出参。")
            if st.button("▶ 按漏测清单自动测（能测的测、不能测的出手测清单）", type="primary", key="gap_test_run"):
                with st.spinner("自动测试中…（会真实造数，可能几分钟，请勿关闭页面）"):
                    res = client.post("/agent/gap-test", json={
                        "source_task_id": gap_task, "max_steps": 15,
                    }, timeout=1800)
                st.session_state["gap_test_result"] = res
        _render_result(st.session_state.get("gap_test_result"), prefix="gaptest")


def _namespaces(client) -> list:
    metas = client.get("/tools").get("data") or []
    seen: list = []
    for m in metas:
        ns = m.get("namespace")
        if ns and ns not in seen:
            seen.append(ns)
    return seen or ["pfpt", "marketing", "pm"]


def _render_result(res, prefix: str = "ex") -> None:
    if not res:
        return
    st.divider()
    if res.get("code") != 200:
        st.error(f"[{res.get('code')}] {res.get('msg')}")
        return
    data = res.get("data") or {}
    task_id = data.get("task_id")
    st.markdown(f"**执行结果**　状态：`{data.get('status')}`　任务ID：`{task_id}`")
    if data.get("status") == "成功":
        st.success("探索完成")
    else:
        st.error("探索未成功（详见下方轨迹 / 执行记录）")

    steps = data.get("steps") or []
    tool_steps = [s for s in steps if s.get("type") == "tool"]
    fails = [s for s in tool_steps if not s.get("ok")]
    if tool_steps:
        st.markdown("**执行轨迹**")
        st.dataframe([{
            "步": s.get("step"), "工具": s.get("tool"),
            "成功": "✅" if s.get("ok") else "❌",
            "key": json.dumps(s.get("key") or {}, ensure_ascii=False),
            "错误": s.get("error"),
        } for s in tool_steps], use_container_width=True)
    if fails:
        st.warning(f"有 {len(fails)} 个失败步骤（含入参/出参，详见下单工具 trace 与执行记录）")

    final = data.get("final")
    st.markdown("**测试报告**")
    if final:
        st.markdown(final)
    else:
        st.info("（无最终报告文本，详见「执行记录」）")

    c1, c2 = st.columns(2)
    c1.download_button("⬇ 下载测试报告(.md)", data=(final or "").encode("utf-8"),
                       file_name=f"测试报告_{task_id}.md", mime="text/markdown", key=f"{prefix}_dl_md")
    c2.download_button("⬇ 下载完整轨迹(.json)",
                       data=json.dumps(res, ensure_ascii=False, indent=2).encode("utf-8"),
                       file_name=f"探索轨迹_{task_id}.json", mime="application/json", key=f"{prefix}_dl_json")
    if task_id:
        st.caption(f"完整记录可在「执行记录」查看（任务 #{task_id}，类型 agent；含 failures 与每步 trace）")
