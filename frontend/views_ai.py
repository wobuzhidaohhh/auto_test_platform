"""AI 统一入口：记录列表 / 记录详情（确认保存/驳回）/ 新建生成。"""
import streamlit as st

from frontend.common import get_screen, goto, page_header, show


def render_ai(client) -> None:
    screen, sel = get_screen()
    if screen == "new":
        _generate(client)
    elif screen == "detail":
        _detail(client, sel)
    else:
        _list(client)


def _list(client) -> None:
    st.subheader("AI 生成记录")
    c1, c2 = st.columns([4, 1])
    bc = c1.text_input("按业务编码筛选", key="ai_f")
    if c2.button("＋ 新建生成", key="ai_new"):
        goto("new")
        st.rerun()

    items = client.get("/ai/records", params={"business_code": bc or None}).get("data") or []
    st.caption(f"共 {len(items)} 条记录")
    if not items:
        st.info("暂无 AI 记录，点右上角「＋ 新建生成」")
        return

    header = st.columns([1, 3, 2, 2, 3])
    for col, title in zip(header, ["id", "业务编码", "状态", "模型", "操作"]):
        col.markdown(f"**{title}**")
    for it in items:
        cols = st.columns([1, 3, 2, 2, 3])
        cols[0].write(it["id"])
        cols[1].write(it["business_code"])
        cols[2].write(it["status"])
        cols[3].write(it.get("model_name") or "-")
        b1, b2 = cols[4].columns(2)
        if b1.button("查看", key=f"ai_open_{it['id']}"):
            goto("detail", it["id"])
            st.rerun()
        if b2.button("删除", key=f"ai_del_{it['id']}"):
            show(client.delete(f"/ai/records/{it['id']}"), "删除")
            st.rerun()



def _preview_cases(cases: list[dict]) -> None:
    """AI 记录详情里的用例预览：按类型分表，表头与用例库保持一致（中文列名）。"""
    ifaces = [c for c in cases if c.get("case_type") == "interface"]
    funcs = [c for c in cases if c.get("case_type") != "interface"]
    if ifaces:
        st.markdown(f"接口测试用例 · {len(ifaces)} 条")
        st.dataframe([{
            "用例编号": c.get("case_no"), "规则分组": c.get("rule_group"),
            "关联老逻辑编号": c.get("legacy_no"), "用例名称": c.get("case_name"),
            "优先级": c.get("priority"), "前置条件": c.get("precondition"),
            "方法": c.get("method"), "路径": c.get("api_path"),
            "入参": c.get("request_body"), "预期": c.get("expect_result"),
        } for c in ifaces], use_container_width=True)
    if funcs:
        st.markdown(f"功能测试用例 · {len(funcs)} 条")
        st.dataframe([{
            "用例ID": c.get("case_no"), "所属模块": c.get("module"), "功能点": c.get("feature_point"),
            "用例标题": c.get("case_name"), "前置条件": c.get("precondition"),
            "操作步骤": c.get("steps"), "预期结果": c.get("expected"),
            "实际结果": c.get("actual"), "优先级": c.get("priority"),
        } for c in funcs], use_container_width=True)


def _detail(client, rec_id) -> None:
    r = client.get(f"/ai/records/{rec_id}").get("data") or {}
    page_header(f"AI 记录详情 · #{r.get('id')}")
    warning = st.session_state.pop("ai_doc_warning", None)
    if warning:
        st.warning(warning)
    st.write(f"业务编码：`{r.get('business_code')}`　状态：`{r.get('status')}`　模型：`{r.get('model_name')}`")
    if r.get("prompt"):
        if len(r["prompt"]) > 500:
            with st.expander(f"提示词 / 需求文档（{len(r['prompt'])} 字）"):
                st.text(r["prompt"])
        else:
            st.caption(f"提示词：{r['prompt']}")

    preview = r.get("ai_raw_output") or {}
    if preview.get("business"):
        biz = preview["business"]
        st.info(f"业务：{biz.get('business_name')}（{biz.get('business_code')}）")
    if preview.get("chain"):
        st.markdown("**生成的链路（接口顺序）**")
        nodes = preview["chain"].get("nodes") or []
        st.info(" → ".join(f"接口{i + 1}({n.get('description') or n['api_path']})" for i, n in enumerate(nodes)))
        st.dataframe(nodes, use_container_width=True)
    if preview.get("cases"):
        st.markdown("**生成的用例（预览）**")
        _preview_cases(preview["cases"])
    if not preview.get("chain") and not preview.get("cases"):
        st.markdown("**AI 原始输出**")
        st.json(preview)

    if r.get("error_message"):
        st.warning(r["error_message"])

    if r.get("status") == "待确认":
        st.divider()
        c1, c2 = st.columns(2)
        save_chain = c1.checkbox("保存链路快照", value=True, key="ai_d_save_chain")
        save_cases = c2.checkbox("保存用例", value=True, key="ai_d_save_cases")
        b1, b2 = st.columns(2)
        if b1.button("确认保存（人工确认后落库）", key="ai_d_confirm"):
            show(client.post("/ai/generate/confirm", json={
                "record_id": rec_id, "save_chain": save_chain, "save_cases": save_cases,
            }), "确认保存")
        if b2.button("驳回", key="ai_d_reject"):
            show(client.post(f"/ai/records/{rec_id}/reject"), "驳回")

    st.divider()
    if st.button("删除该记录", key="ai_d_del"):
        show(client.delete(f"/ai/records/{rec_id}"), "删除")
        goto("list")
        st.rerun()


def _generate(client) -> None:
    page_header("新建生成（AI 预览 → 人工确认）")
    uploaded = st.file_uploader(
        "上传需求文档（.docx，可选；上传后按文档内容生成）", type=["docx"], key="ai_doc",
    )
    if uploaded is not None:
        st.caption(f"已选择：{uploaded.name}（{uploaded.size / 1024:.1f} KB，上限 10MB；.doc 请先另存为 .docx）")
    with st.form("ai_generate"):
        business_code = st.text_input("业务编码")
        prompt = st.text_area("自然语言指令", placeholder="例如：根据业务描述生成采购链路和用例")
        project_url = st.text_input("项目链接(可选)")
        create_user = st.text_input("创建人")
        if st.form_submit_button("调用AI生成（仅预览，不落库）"):
            if uploaded is not None:
                result = client.post("/ai/generate-upload", data={
                    "business_code": business_code, "prompt": prompt,
                    "project_url": project_url or "", "create_user": create_user or "",
                }, files={"file": (uploaded.name, uploaded.getvalue(),
                                   "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
                    timeout=330)  # Agent 可能跑几分钟，放宽超时（默认 60s 会误报失败）
            else:
                result = client.post("/ai/generate", json={
                    "business_code": business_code, "prompt": prompt,
                    "project_url": project_url or None, "create_user": create_user or None,
                }, timeout=330)
            show(result, "AI生成")
            if result.get("code") == 200:
                if result["data"].get("doc_warning"):
                    st.session_state["ai_doc_warning"] = result["data"]["doc_warning"]
                goto("detail", result["data"]["record_id"])
                st.rerun()
