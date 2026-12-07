"""测试工具模块（占位）。

后续把团队自研的测试小工具挂在这里：每个工具一张卡片，点进去是独立子页面。
"""
import streamlit as st


def render_tools(client) -> None:
    st.subheader("测试工具")
    st.info("这里用于放置团队自研的测试小工具（占位页，后续逐步补充）。")

    st.markdown("**规划中**")
    st.markdown(
        "- 造数工具（按业务生成测试数据）\n"
        "- 接口签名 / 加解密工具\n"
        "- 报文对比 / JSON Diff\n"
        "- 常用转换（时间戳、编码、地址等）\n"
        "- Mock 服务管理（本地联调目标 API）"
    )

    st.divider()
    st.caption("新增工具时的约定：在本页加一个「工具卡片」，点进去进入该工具的子页面（沿用二级页面模式）。")
