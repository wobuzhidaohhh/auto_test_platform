# -*- coding: utf-8 -*-
"""测试工具页：工具清单（AI 可发现）+ 手动试调（统一信封展示）。

数据来自后端 /tools（清单）、/tools/{name}（定义）、/tools/{name}/invoke（调用）。
"""
import streamlit as st

from frontend.common import get_screen, goto, page_header, parse_json


def render_tools(client) -> None:
    screen, sel = get_screen()
    if screen == "detail" and sel:
        _detail(client, sel)
    else:
        _list(client)


def _list(client) -> None:
    st.subheader("测试工具（AI 可发现 · 可调用）")
    c1, c2 = st.columns([4, 1])
    ns = c1.text_input("按命名空间筛选（marketing / pm）", key="tools_ns")
    if c2.button("刷新", key="tools_refresh"):
        st.rerun()

    result = client.get("/tools", params={"namespace": ns.strip() or None})
    metas = result.get("data") or []
    st.caption(f"共 {len(metas)} 个工具（{result.get('msg')}）")
    if not metas:
        st.info("暂无工具：确认后端已启动、且 .env 已配置 MARKETING_AUTOTEST_PATH")
        return

    head = st.columns([4, 3, 1, 1, 1])
    for col, title in zip(head, ["工具名", "标题", "类型", "只读", "操作"]):
        col.markdown(f"**{title}**")
    for m in metas:
        cols = st.columns([4, 3, 1, 1, 1])
        cols[0].markdown(f"`{m['name']}`")
        cols[1].write(m.get("title"))
        cols[2].write(m.get("kind"))
        cols[3].write("是" if m.get("read_only") else "否")
        if cols[4].button("试调", key=f"tool_open_{m['name']}"):
            goto("detail", m["name"])
            st.rerun()


def _detail(client, name: str) -> None:
    meta = client.get(f"/tools/{name}").get("data") or {}
    page_header(f"工具详情 · {name}")
    if not meta:
        st.error("工具不存在")
        return
    st.write(f"**{meta.get('title')}**　命名空间=`{meta.get('namespace')}`　"
             f"类型=`{meta.get('kind')}`　只读=`{meta.get('read_only')}`")
    st.caption(meta.get("description") or "")
    if meta.get("side_effects"):
        st.warning("副作用：" + "；".join(meta["side_effects"]))
    if meta.get("preconditions"):
        st.info("前置条件：" + "；".join(meta["preconditions"]))

    with st.expander("入参 Schema (input_schema)", expanded=True):
        st.json(meta.get("input_schema") or {})
    with st.expander("出参 Schema (output_schema)"):
        st.json(meta.get("output_schema") or {})

    st.divider()
    st.markdown("**手动试调**")
    args_text = st.text_area("入参(JSON)", value="{}", key=f"tool_args_{name}", height=120)
    if st.button("调用", key=f"tool_invoke_{name}"):
        args = parse_json(args_text, {})
        if args is None:
            return
        res = client.post(f"/tools/{name}/invoke", json=args, timeout=330)
        if res.get("code") != 200:
            st.error(f"[{res.get('code')}] {res.get('msg')}")
            return
        env = res.get("data") or {}
        if env.get("ok"):
            st.success(f"调用成功（{env.get('elapsed_ms')}ms，task_id={env.get('task_id')}）")
        else:
            st.error(f"调用失败：{env.get('error')}")
        with st.expander("统一信封", expanded=True):
            st.json(env)

