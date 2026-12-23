"""深色主题 / 顶部固定导航 / 侧边栏（纯样式与导航，不含业务逻辑）。

配色：底 #121218 · 卡片 #1b1b28 · 主色 #7c3aed · 文字浅灰。
顶部导航用 HTML 链接 + ?page=xxx 查询参数实现「固定横向导航栏」；
模块内部的下钻（列表/详情/新建）仍由各 view 模块的 session_state 控制。
"""
import streamlit as st

BASE_URL_KEY = "backend_base_url"   # 后端地址（侧边栏）
GLOBAL_ENV_KEY = "global_env_id"    # 侧边栏「当前环境」-> 各页面默认执行环境

# 顶部导航：(key, 显示名)，顺序即导航顺序
MODULES = [
    ("ai", "AI生成用例"),
    ("explore", "自主探索"),
    ("chat", "测试助手"),
    ("snapshot", "快照链路管理"),
    ("case", "测试用例库"),
    ("tools", "测试工具"),
    ("script", "回归脚本管理"),
    ("task", "执行记录"),
    ("report", "测试报告"),
    ("env", "环境管理"),
]

# 自定义 CSS（无动画、无特效，仅深色统一风格）
_CSS = """
<style>
/* ---------- 隐藏原生头部 / 侧栏 / 菜单 / footer / Deploy ----------
   不使用侧边栏：连接状态放顶栏右侧，当前环境在「环境管理」里切换 */
header[data-testid="stHeader"],
[data-testid="stSidebar"],
[data-testid="stSidebarCollapsedControl"],
[data-testid="stSidebarCollapseButton"],
#MainMenu, footer,
[data-testid="stToolbar"],
[data-testid="stDecoration"],
[data-testid="stStatusWidget"] { display: none !important; }

/* ---------- 页面底色 ---------- */
.stApp, [data-testid="stAppViewContainer"] { background: #121218; }
.block-container { padding-top: 4.8rem !important; padding-bottom: 3rem !important; max-width: 1500px; }

/* ---------- 顶部固定导航栏 ---------- */
.topbar {
  position: fixed; top: 0; left: 0; right: 0; height: 56px; z-index: 99999;
  display: flex; align-items: center; gap: 26px; padding: 0 24px;
  background: #16161f; border-bottom: 1px solid #262636;
}
.topbar .brand { color: #eaeaf3; font-size: 16px; font-weight: 600; letter-spacing: .3px; white-space: nowrap; }
.topbar .nav { display: flex; gap: 6px; flex-wrap: wrap; }
.topbar .spacer { flex: 1; }
.topbar .status { font-size: 13px; color: #7ee2a8; white-space: nowrap; }
.topbar .status.off { color: #f87171; }
.topbar .nav-item {
  color: #9aa0b4; text-decoration: none !important; font-size: 14px;
  padding: 7px 14px; border-radius: 8px; border: 1px solid transparent;
}
.topbar .nav-item:hover { color: #ffffff; background: #22222f; }
.topbar .nav-item.active { color: #ffffff; background: #7c3aed; }

/* ---------- 卡片（st.container(border=True) 的容器）---------- */
[data-testid="stVerticalBlockBorderWrapper"] {
  background: #1b1b28; border: 1px solid #262636; border-radius: 12px;
}

/* ---------- 输入框 / 下拉 / 文本域 ---------- */
input, textarea,
[data-baseweb="input"], [data-baseweb="base-input"],
[data-baseweb="select"] > div, [data-baseweb="textarea"] {
  background: #14141d !important; border-color: #2f2f42 !important;
  color: #e5e7eb !important; border-radius: 8px !important;
}
[data-baseweb="select"] svg { fill: #9aa0b4; }

/* ---------- 按钮 ---------- */
.stButton > button, .stFormSubmitButton > button, .stDownloadButton > button {
  border-radius: 8px !important; border: 1px solid #33334a !important;
  background: #22222f !important; color: #e5e7eb !important;
}
.stButton > button:hover, .stFormSubmitButton > button:hover { border-color: #7c3aed !important; color: #ffffff !important; }
.stButton > button[kind="primary"], .stFormSubmitButton > button[kind="primary"] {
  background: #7c3aed !important; border-color: #7c3aed !important; color: #ffffff !important;
}

/* ---------- 文字与标题（收敛字号，稳重）---------- */
h1, h2, h3, h4 { color: #eaeaf3 !important; }
h1 { font-size: 1.35rem !important; }
h2 { font-size: 1.12rem !important; }
h3 { font-size: 1rem !important; }
label, .stMarkdown p, [data-testid="stCaptionContainer"], .stCaption { color: #c9cad6 !important; }
code { color: #c4b5fd !important; background: #1a1a26 !important; }

/* ---------- 表格 / 分区线 / 提示条 ---------- */
[data-testid="stDataFrame"], [data-testid="stDataEditor"] { border: 1px solid #262636; border-radius: 10px; }
hr { border-color: #262636 !important; }
[data-testid="stAlert"] { border-radius: 10px; }
</style>
"""


def inject_css() -> None:
    """注入自定义 CSS（每次 rerun 都注入）。"""
    st.markdown(_CSS, unsafe_allow_html=True)


def current_module() -> str:
    """读取 ?page=xxx 得到当前模块；非法/缺省回落 snapshot。"""
    page = st.query_params.get("page", "snapshot")
    if isinstance(page, list):
        page = page[0]
    return page if page in {k for k, _ in MODULES} else "snapshot"


def top_nav(current: str, online: bool | None = None) -> None:
    """渲染顶部固定导航栏（右侧显示后端连接状态）。"""
    items = "".join(
        f'<a class="nav-item{" active" if key == current else ""}" target="_self" href="?page={key}">{label}</a>'
        for key, label in MODULES
    )
    status = ""
    if online is True:
        status = '<span class="spacer"></span><span class="status">● 后端已连接</span>'
    elif online is False:
        status = ('<span class="spacer"></span>'
                  '<span class="status off">● 后端未连接，请运行 uvicorn app.main:app --reload</span>')
    st.markdown(
        f'<div class="topbar"><div class="brand">🧪 自动化测试平台</div>'
        f'<nav class="nav">{items}</nav>{status}</div>',
        unsafe_allow_html=True,
    )


def env_selector(client) -> None:
    """侧边栏「当前环境」选择，写入 session_state[GLOBAL_ENV_KEY]。"""
    st.markdown("##### 执行环境")
    envs = client.get("/environments").get("data") or []
    mapping: dict[str, int] = {"（不使用环境）": 0}
    for env in envs:
        mapping[env["env_name"]] = env["id"]
    labels = list(mapping)
    cur = st.session_state.get(GLOBAL_ENV_KEY)
    idx = list(mapping.values()).index(cur) if cur in mapping.values() else 0
    pick = st.selectbox("当前环境", labels, index=idx, key="global_env_label")
    st.session_state[GLOBAL_ENV_KEY] = mapping[pick]
    st.caption("各页面的「执行环境」默认取这里的值")
