"""Streamlit 前端入口（多级导航：列表 -> 详情 -> 新建）。

启动：
    1) 后端： uvicorn app.main:app --reload
    2) 前端： streamlit run frontend/app.py
"""
import pathlib
import sys

# 允许在任意工作目录下执行 `streamlit run frontend/app.py`：
# Streamlit 只把「脚本所在目录」(frontend/) 加入 sys.path，这里补上项目根目录，
# 保证 `from frontend.xxx` / `from app.xxx` 能找到包（与 scripts/*.py 的约定一致）。
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

import streamlit as st

from frontend.common import get_client
from frontend.theme import current_module, inject_css, top_nav
from frontend.views_ai import render_ai
from frontend.views_case import render_case
from frontend.views_chat import render_chat
from frontend.views_env import render_environment, render_task
from frontend.views_explore import render_explore
from frontend.views_report import render_report
from frontend.views_script import render_script
from frontend.views_snapshot import render_snapshot
from frontend.views_tools import render_tools

# 顶部导航：key -> 渲染函数（导航顺序见 frontend/theme.MODULES）
RENDERERS = {
    "ai": render_ai,
    "explore": render_explore,
    "chat": render_chat,
    "snapshot": render_snapshot,
    "case": render_case,
    "tools": render_tools,
    "script": render_script,
    "task": render_task,
    "report": render_report,
    "env": render_environment,
}


def main() -> None:
    st.set_page_config(
        page_title="自动化测试平台", page_icon="🧪",
        layout="wide", initial_sidebar_state="collapsed",
    )
    # 1) 注入深色主题 CSS（含隐藏原生头部/侧栏/菜单）
    inject_css()

    # 2) 后端客户端（地址默认 127.0.0.1:8000，可用环境变量 FRONTEND_API_BASE 覆盖）
    client = get_client()

    # 3) 顶部固定导航（?page=xxx 决定当前模块），右侧显示后端连接状态
    module = current_module()
    top_nav(module, client.health().get("code") == 200)

    # 4) 模块内部页面状态（列表 / 详情 / 新建）
    st.session_state.setdefault("screen", "list")
    st.session_state.setdefault("sel", None)

    # 5) 渲染当前模块
    RENDERERS[module](client)


if __name__ == "__main__":
    main()
