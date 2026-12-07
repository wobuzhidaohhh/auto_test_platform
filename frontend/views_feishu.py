"""飞书文档巡检页面。"""
import streamlit as st

from frontend.common import show


def render_feishu(client) -> None:
    st.subheader("飞书文档巡检")
    with st.form("feishu_check"):
        business_code = st.text_input("业务编码", key="fs_bc")
        doc_url = st.text_input("飞书文档地址", key="fs_url")
        mock = st.text_area("模拟新文档内容(可选，调试用)", key="fs_mock", height=80)
        if st.form_submit_button("触发巡检"):
            show(client.post("/feishu/check", json={
                "business_code": business_code,
                "doc_url": doc_url,
                "mock_new_content": mock or None,
            }), "触发巡检")

    st.divider()
    bc = st.text_input("按业务编码筛选记录", key="fs_filter")
    rows = client.get("/feishu/records", params={"business_code": bc or None}).get("data") or []
    st.caption(f"共 {len(rows)} 条巡检记录")
    if not rows:
        st.info("暂无巡检记录")
        return
    st.dataframe(rows, use_container_width=True)
    pick = st.selectbox("选择记录", [f"{x['id']} | {x['check_status']}" for x in rows], key="fs_pick")
    rid = int(pick.split(" | ")[0])
    detail = client.get(f"/feishu/records/{rid}").get("data") or {}
    st.write("变更详情：")
    st.json(detail.get("change_detail"))
    st.write(f"受影响接口：{detail.get('affected_api_list')}")
    st.write(f"受影响快照：{detail.get('affected_snapshot_ids')}　受影响用例：{detail.get('affected_case_ids')}")
    mode = st.radio(
        "更新方案", ["partial", "all"],
        format_func=lambda x: "仅更新受影响项" if x == "partial" else "整条覆盖",
        key="fs_mode",
    )
    c1, c2 = st.columns(2)
    if c1.button("确认更新", key="fs_confirm"):
        show(client.post(f"/feishu/records/{rid}/confirm", json={"mode": mode}), "确认更新")
    if c2.button("忽略本次变更", key="fs_ignore"):
        show(client.post(f"/feishu/records/{rid}/ignore"), "忽略")
