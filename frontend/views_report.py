# -*- coding: utf-8 -*-
"""测试报告：集中展示 AI 生成的报告（漏测分析 / 自动测试结果 / 探索 / 对话）。

与「执行记录」分开，专门放"报告"。数据来自 GET /reports（列表）、GET /tasks/{id}（详情）。
"""
import json

import streamlit as st

from frontend.common import get_screen, goto, page_header, show


def render_report(client) -> None:
    screen, sel = get_screen()
    if screen == "detail" and sel:
        _detail(client, sel)
    else:
        _list(client)


def _list(client) -> None:
    st.subheader("测试报告")
    c1, c2, c3 = st.columns([3, 2, 1])
    kw = c1.text_input("按摘要筛选", key="rep_f")
    kinds = ["全部", "漏测分析", "自动测试结果", "探索报告", "对话"]
    pick = c2.selectbox("类型", kinds, key="rep_kind")
    if c3.button("刷新", key="rep_r"):
        st.rerun()

    items = client.get("/reports").get("data") or []
    if pick != "全部":
        items = [x for x in items if x.get("kind") == pick]
    if kw:
        items = [x for x in items if kw in (x.get("summary") or "") or kw in (x.get("kind") or "")]
    st.caption(f"共 {len(items)} 份报告")
    if not items:
        st.info("暂无测试报告：去「自主探索 / 漏测分析 / 测试助手」跑一次就会生成报告")
        return

    header = st.columns([2, 2, 4, 1, 2])
    for col, title in zip(header, ["时间", "类型", "摘要", "字数", "操作"]):
        col.markdown(f"**{title}**")
    for it in items:
        cols = st.columns([2, 2, 4, 1, 2])
        cols[0].write((it.get("create_time") or "")[:19].replace("T", " "))
        cols[1].write(it.get("kind"))
        cols[2].write(it.get("summary"))
        cols[3].write(it.get("chars"))
        b1, b2 = cols[4].columns(2)
        if b1.button("查看", key=f"rep_open_{it['task_id']}"):
            goto("detail", it["task_id"])
            st.rerun()
        if b2.button("删除", key=f"rep_del_{it['task_id']}"):
            show(client.delete(f"/tasks/{it['task_id']}"), "删除报告")
            st.rerun()


def _detail(client, task_id) -> None:
    t = client.get(f"/tasks/{task_id}").get("data") or {}
    page_header(f"测试报告 · #{task_id}")
    st.write(f"状态：`{t.get('status')}`　时间：`{(t.get('start_time') or '')[:19].replace('T', ' ')}`")
    final = t.get("ai_analysis") or (t.get("report") or {}).get("final")

    st.markdown("**报告内容**")
    if final:
        st.markdown(final)
    else:
        st.info("（无报告文本，详见下方执行轨迹）")

    c1, c2 = st.columns(2)
    c1.download_button("⬇ 下载报告(.md)", data=(final or "").encode("utf-8"),
                       file_name=f"测试报告_{task_id}.md", mime="text/markdown", key="rep_dl_md")
    c2.download_button("⬇ 下载报告(.json)",
                       data=json.dumps(t.get("report"), ensure_ascii=False, indent=2).encode("utf-8"),
                       file_name=f"测试报告_{task_id}.json", mime="application/json", key="rep_dl_json")

    with st.expander("执行轨迹（每步工具/结果）"):
        st.json((t.get("report") or {}).get("steps"))

    is_gap = "漏测分析" in ((t.get("report") or {}).get("goal") or "")
    if is_gap:
        st.divider()
        st.markdown("**基于本报告继续做探索性测试**")
        st.caption("不再重跑漏测分析：直接用这份漏测清单去实测——**能自动测的自动测**（会真实造数），"
                   "**不能测的列在报告最后**成「待人工测试清单」。")
        if st.button("▶ 对这份漏测做探索性测试", type="primary", key=f"rep_gaptest_{task_id}"):
            with st.spinner("探索性测试中…（会真实造数，可能几分钟，请勿关闭页面）"):
                res = client.post("/agent/gap-test", json={
                    "source_task_id": task_id, "max_steps": 15,
                }, timeout=1800)
            st.session_state[f"rep_gaptest_result_{task_id}"] = res
        res = st.session_state.get(f"rep_gaptest_result_{task_id}")
        if res:
            data = res.get("data") or {}
            if data.get("task_id"):
                st.success(f"完成：task #{data.get('task_id')}（{data.get('status')}）")
            st.markdown(data.get("final") or "（无内容）")
            c1, c2 = st.columns(2)
            c1.download_button("⬇ 下载本次结果(.md)", data=(data.get("final") or "").encode("utf-8"),
                               file_name=f"自动测试结果_{data.get('task_id')}.md", mime="text/markdown",
                               key=f"rep_gaptest_md_{task_id}")
            c2.download_button("⬇ 下载轨迹(.json)",
                               data=json.dumps(res, ensure_ascii=False, indent=2).encode("utf-8"),
                               file_name=f"自动测试结果_{data.get('task_id')}.json", mime="application/json",
                               key=f"rep_gaptest_json_{task_id}")
            st.caption("本次结果也作为一份「自动测试结果」出现在「测试报告」列表里。")

    st.divider()
    if st.button("删除该报告", key="rep_d_del"):
        show(client.delete(f"/tasks/{task_id}"), "删除")
        goto("list")
        st.rerun()
