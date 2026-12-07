"""长链路快照：列表 / 详情（接口顺序 + 执行到某步 + 版本回退）/ 新建。"""
import streamlit as st

from frontend.common import cell_text, env_selector_input, get_screen, goto, page_header, parse_json, show

NEW_COLUMNS = ["中文名", "方法", "路径", "请求体(JSON)", "参数映射(JSON)"]
DEFAULT_NODES = [
    {"中文名": "创建订单", "方法": "POST", "路径": "/api/create",
     "请求体(JSON)": '{"name": "po"}', "参数映射(JSON)": ""},
    {"中文名": "确认订单", "方法": "POST", "路径": "/api/confirm",
     "请求体(JSON)": '{"order_id": null}', "参数映射(JSON)": '{"order_id": "prev.data.orderNo"}'},
]


def render_snapshot(client) -> None:
    screen, sel = get_screen()
    if screen == "new":
        _new(client)
    elif screen == "detail":
        _detail(client, sel)
    else:
        _list(client)


def _list(client) -> None:
    st.subheader("业务链路")
    c1, c2 = st.columns([4, 1])
    bc = c1.text_input("按业务编码筛选", key="snap_f")
    if c2.button("＋ 新建链路", key="snap_new"):
        goto("new")
        st.rerun()

    items = client.get("/snapshots", params={"business_code": bc or None}).get("data") or []
    latest: dict = {}  # 每个业务编码只展示最新版本
    for it in items:
        key = it["business_code"]
        if key not in latest or it["id"] > latest[key]["id"]:
            latest[key] = it
    rows = sorted(latest.values(), key=lambda x: x["id"], reverse=True)

    st.caption(f"共 {len(rows)} 条业务链路（每行显示最新版本）")
    if not rows:
        st.info("暂无业务链路，点右上角「＋ 新建链路」创建")
        return

    header = st.columns([2, 3, 1, 1, 1])
    for col, title in zip(header, ["业务编码", "链路名称", "版本", "节点数", "操作"]):
        col.markdown(f"**{title}**")
    for r in rows:
        cols = st.columns([2, 3, 1, 1, 1])
        cols[0].write(r["business_code"])
        cols[1].write(r["chain_name"])
        cols[2].write(r["version"])
        cols[3].write(r["node_count"])
        if cols[4].button("查看", key=f"snap_open_{r['id']}"):
            goto("detail", r["id"])
            st.rerun()


def _detail(client, chain_id) -> None:
    detail = client.get(f"/snapshots/{chain_id}").get("data") or {}
    page_header(f"链路详情 · {detail.get('chain_name') or chain_id}")
    st.write(f"业务编码：`{detail.get('business_code')}`　当前版本：`{detail.get('version')}`")
    if detail.get("description"):
        st.caption(detail["description"])

    nodes = detail.get("nodes") or []
    if not nodes:
        st.warning("该链路没有节点")
        return

    seq = " → ".join(f"接口{i + 1}({n.get('description') or n['api_path']})" for i, n in enumerate(nodes))
    st.markdown("**接口顺序**")
    st.info(seq)
    st.dataframe(
        [{"步骤": i + 1, "中文名": n.get("description"), "方法": n["method"], "路径": n["api_path"],
          "请求体": n.get("request_body"), "参数映射": n.get("param_map")} for i, n in enumerate(nodes)],
        use_container_width=True,
    )

    st.divider()
    st.markdown("**执行**")
    env_id, base_url = env_selector_input(client, "snap_env")
    exec_key = f"snap_exec_result_{chain_id}"

    c1, c2 = st.columns(2)
    if c1.button("▶ 一键执行整条链路", type="primary", key="snap_exec_all"):
        st.session_state[exec_key] = client.post(
            f"/snapshots/{chain_id}/execute", json={"env_id": env_id, "base_url": base_url}
        )
    with c2:
        stop_options = [f"第{i + 1}步：{n.get('description') or n['api_path']}" for i, n in enumerate(nodes)]
        picked = st.selectbox("断点执行到", stop_options, key="snap_stop_pick")
        if st.button("执行到该步（stop_step 断点）", key="snap_exec_stop"):
            st.session_state[exec_key] = client.post(f"/snapshots/{chain_id}/execute", json={
                "env_id": env_id, "base_url": base_url, "stop_step": stop_options.index(picked) + 1,
            })

    if exec_key in st.session_state:
        _render_execution(st.session_state[exec_key], chain_id)

    st.divider()
    st.markdown("**版本与操作**")
    vers = client.get(f"/snapshots/{chain_id}/versions").get("data") or []
    st.dataframe(vers, use_container_width=True)
    vpick = st.selectbox("选择要回退的版本", [f"{v['version']} (id={v['id']})" for v in vers], key="snap_ver")
    b1, b2 = st.columns(2)
    if b1.button("回退到该版本", key="snap_rollback"):
        vid = int(vpick.rsplit("id=", 1)[1].rstrip(")"))
        show(client.post(f"/snapshots/{vid}/rollback"), "回退")
    if b2.button("删除当前链路", key="snap_del"):
        show(client.delete(f"/snapshots/{chain_id}"), "删除")
        goto("list")
        st.rerun()


def _render_execution(result: dict, chain_id: int) -> None:
    """展示链路执行结果：真实状态 + 分步明细（含 param_map 注入后的请求体）。"""
    if result.get("code") != 200:
        st.error(f"执行失败：[{result.get('code')}] {result.get('msg')}")
        return
    data = result.get("data") or {}
    steps = (data.get("report") or {}).get("steps") or []

    if data.get("status") == "成功":
        st.success(f"链路执行成功（task_id={data.get('task_id')}，共执行 {data.get('executed_steps')} 步）")
    else:
        reason = (data.get("report") or {}).get("error") or data.get("status")
        st.error(f"链路执行失败（task_id={data.get('task_id')}）：{reason}")

    if steps:
        st.markdown("**分步明细**（请求体里的值 = param_map 已从上游响应注入后的结果）")
        for step in steps:
            flag = "✅" if step.get("success") else "❌"
            with st.container(border=True):
                st.markdown(
                    f"{flag} **第 {step['sort']} 步** · `{step['method']} {step['api_path']}`　"
                    f"状态={step.get('status_code')}　耗时={step.get('elapsed_ms')}ms"
                )
                if step.get("description"):
                    st.caption(step["description"])
                left, right = st.columns(2)
                with left:
                    st.caption("请求体（注入后）")
                    st.json(step.get("request_body"))
                with right:
                    st.caption("响应体")
                    st.json(step.get("response_body"))
                if step.get("error"):
                    st.error(step["error"])

    with st.expander("原始返回（含 run_log）"):
        st.json(result)
    if st.button("清除结果", key=f"snap_clear_{chain_id}"):
        st.session_state.pop(f"snap_exec_result_{chain_id}", None)
        st.rerun()


def _new(client) -> None:
    page_header("新建链路")
    chain_name = st.text_input("链路名称", key="snap_new_name")
    business_code = st.text_input("业务编码", key="snap_new_bc")
    description = st.text_input("链路描述", key="snap_new_desc")
    st.caption("节点：按行顺序即执行顺序；「中文名」会显示在链路顺序里。")
    edited = st.data_editor(
        DEFAULT_NODES, num_rows="dynamic", use_container_width=True, key="snap_new_nodes",
        column_config={"中文名": st.column_config.TextColumn(width="small")},
    )
    if st.button("保存链路", key="snap_new_save"):
        nodes = []
        for i, row in enumerate(edited.to_dict("records"), start=1):
            path = cell_text(row, "路径")
            if not path:
                continue
            nodes.append({
                "sort": i,
                "description": cell_text(row, "中文名") or None,
                "method": cell_text(row, "方法") or "GET",
                "api_path": path,
                "request_body": parse_json(cell_text(row, "请求体(JSON)")),
                "param_map": parse_json(cell_text(row, "参数映射(JSON)")),
            })
        result = client.post("/snapshots", json={
            "chain_name": chain_name, "business_code": business_code,
            "description": description or None, "nodes": nodes,
        })
        show(result, "新建链路")
        if result.get("code") == 200:
            goto("detail", result["data"]["id"])
            st.rerun()
