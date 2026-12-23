"""环境配置 / 任务记录：列表 / 详情 / 新建。"""
import json

import streamlit as st

from frontend.common import get_screen, goto, page_header, parse_json, show


def render_environment(client) -> None:
    screen, sel = get_screen()
    if screen == "new":
        _env_new(client)
    elif screen == "detail":
        _env_detail(client, sel)
    else:
        _env_list(client)


def render_task(client) -> None:
    screen, sel = get_screen()
    if screen == "detail":
        _task_detail(client, sel)
    else:
        _task_list(client)


# --------------------------- 环境 --------------------------- #
def _env_list(client) -> None:
    st.subheader("环境管理")
    st.caption("在这里把某个环境设为「当前环境」后，各页面的执行环境会默认使用它（执行时也可单独切换）")

    c1, c2 = st.columns([4, 1])
    f = c1.text_input("按环境名筛选", key="env_f")
    if c2.button("＋ 新增环境", key="env_new"):
        goto("new")
        st.rerun()

    items = client.get("/environments", params={"env_name": f or None}).get("data") or []
    st.caption(f"共 {len(items)} 个环境（列表不含 headers）")
    if not items:
        st.info("暂无环境，点右上角「＋ 新增环境」")
        return

    current = st.session_state.get("global_env_id")
    header = st.columns([3, 4, 2, 2, 1])
    for col, title in zip(header, ["环境名称", "BaseUrl", "当前环境", "创建人", "操作"]):
        col.markdown(f"**{title}**")
    for it in items:
        cols = st.columns([3, 4, 2, 2, 1])
        cols[0].write(it["env_name"])
        cols[1].write(it["base_url"])
        if it["id"] == current:
            cols[2].markdown("✅ **当前**")
        elif cols[2].button("设为当前", key=f"env_use_{it['id']}"):
            st.session_state["global_env_id"] = it["id"]
            st.rerun()
        cols[3].write(it.get("create_user") or "-")
        if cols[4].button("查看", key=f"env_open_{it['id']}"):
            goto("detail", it["id"])
            st.rerun()


def _env_detail(client, env_id) -> None:
    e = client.get(f"/environments/{env_id}").get("data") or {}
    page_header(f"环境详情 · {e.get('env_name')}")
    st.write(f"BaseUrl：`{e.get('base_url')}`")
    st.markdown("**公共 Headers / Token**")
    st.json(e.get("headers"))
    if e.get("remark"):
        st.caption(e["remark"])
    st.divider()
    if st.button("删除该环境", key="env_d_del"):
        show(client.delete(f"/environments/{env_id}"), "删除")
        goto("list")
        st.rerun()


def _env_new(client) -> None:
    page_header("新增环境")
    with st.form("env_create"):
        name = st.text_input("环境名称")
        base_url = st.text_input("BaseUrl")
        headers = st.text_area("公共 Headers / Token (JSON)", height=120)
        remark = st.text_input("备注")
        user = st.text_input("创建人")
        if st.form_submit_button("保存环境"):
            result = client.post("/environments", json={
                "env_name": name, "base_url": base_url, "headers": parse_json(headers),
                "remark": remark or None, "create_user": user or None,
            })
            show(result, "新增环境")
            if result.get("code") == 200:
                goto("detail", result["data"]["id"])
                st.rerun()


# --------------------------- 任务 --------------------------- #
def _task_list(client) -> None:
    st.subheader("任务记录")
    c1, c2 = st.columns(2)
    tt = c1.selectbox("任务类型", ["", "snapshot", "case", "script_interface", "script_ui", "tool", "agent"], key="task_tt")
    stt = c2.selectbox("状态", ["", "待确认", "执行中", "成功", "失败"], key="task_st")

    items = client.get("/tasks", params={"task_type": tt or None, "status": stt or None}).get("data") or []
    st.caption(f"共 {len(items)} 条任务")
    if not items:
        st.info("暂无任务记录")
        return

    header = st.columns([1, 2, 2, 2, 3])
    for col, title in zip(header, ["id", "类型", "状态", "rel_id", "操作"]):
        col.markdown(f"**{title}**")
    for it in items:
        cols = st.columns([1, 2, 2, 2, 3])
        cols[0].write(it["id"])
        cols[1].write(it["task_type"])
        cols[2].write(it["status"])
        cols[3].write(it["rel_id"])
        b1, b2 = cols[4].columns(2)
        if b1.button("查看", key=f"task_open_{it['id']}"):
            goto("detail", it["id"])
            st.rerun()
        if b2.button("删除", key=f"task_del_{it['id']}"):
            show(client.delete(f"/tasks/{it['id']}"), "删除")
            st.rerun()


def _task_detail(client, task_id) -> None:
    t = client.get(f"/tasks/{task_id}").get("data") or {}
    page_header(f"任务详情 · #{t.get('id')}")
    st.write(f"类型：`{t.get('task_type')}`　状态：`{t.get('status')}`　环境：`{t.get('env_id')}`")
    st.markdown("**执行日志**")
    st.text_area("run_log", t.get("run_log") or "", height=240, key="task_log_ta", label_visibility="collapsed")
    st.markdown("**执行报告**")
    st.json(t.get("report"))
    report = t.get("report") or {}
    final_text = report.get("final") or t.get("ai_analysis")
    dl1, dl2 = st.columns(2)
    if final_text:
        dl1.download_button("⬇ 下载报告(.md)", data=str(final_text).encode("utf-8"),
                            file_name=f"报告_task{t.get('id')}.md", mime="text/markdown", key="task_dl_md")
    dl2.download_button("⬇ 下载报告(.json)",
                        data=json.dumps(report, ensure_ascii=False, indent=2).encode("utf-8"),
                        file_name=f"报告_task{t.get('id')}.json", mime="application/json", key="task_dl_json")
    if t.get("ai_analysis"):
        st.info(t["ai_analysis"])

    st.divider()
    if st.button("删除该任务", key="task_d_del"):
        show(client.delete(f"/tasks/{task_id}"), "删除")
        goto("list")
        st.rerun()
