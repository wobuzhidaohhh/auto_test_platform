"""Streamlit 前端公共工具（展示 + 多级导航）。"""
import json
import math
import os

import streamlit as st

from frontend.api_client import DEFAULT_BASE_URL, ApiClient


def get_client(base_url: str | None = None) -> ApiClient:
    """后端地址：默认 127.0.0.1:8000，可用环境变量 FRONTEND_API_BASE 覆盖。"""
    return ApiClient(base_url or os.environ.get("FRONTEND_API_BASE", DEFAULT_BASE_URL))


def show(result: dict, ok_msg: str = "操作成功", expander: bool = True) -> None:
    """统一展示后端 {code,msg,data} 返回。"""
    if result.get("code") == 200:
        st.success(f"{ok_msg}（{result.get('msg')}）")
    else:
        st.error(f"[{result.get('code')}] {result.get('msg')}")
    if expander:
        with st.expander("原始返回"):
            st.json(result)


def parse_json(text, default=None):
    """解析 JSON 文本；空/非字符串返回 default，解析失败给出提示。"""
    if not isinstance(text, str):
        return default
    text = text.strip()
    if not text:
        return default
    try:
        return json.loads(text)
    except Exception as exc:  # noqa: BLE001
        st.warning(f"JSON 解析失败：{exc}")
        return default


def parse_env_vars(text, default=None):
    """解析「额外环境变量」，两种写法都支持：

    1) JSON：  {"AUTH_TOKEN": "xxx", "BUSINESS_ID": "1"}
    2) 每行一条：AUTH_TOKEN=xxx
                BUSINESS_ID=1
    """
    if not isinstance(text, str):
        return default
    raw = text.strip()
    if not raw:
        return default
    if raw.startswith("{"):
        return parse_json(raw, default)
    env: dict[str, str] = {}
    for line in raw.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        key, sep, value = line.partition("=")
        key = key.strip()
        if not sep or not key:
            st.warning(f"这行不是 KEY=VALUE 格式，已跳过：{line}")
            continue
        env[key] = value.strip()
    return env or default


def cell_text(row, key: str) -> str:
    """从 data_editor 的行里安全取字符串（处理 None / NaN）。"""
    value = row.get(key)
    if value is None:
        return ""
    if isinstance(value, float) and math.isnan(value):
        return ""
    return str(value).strip()


# --------------------------------------------------------------------------- #
# 多级导航：screen ∈ {list, detail, new}，sel 为当前选中的业务 id
# --------------------------------------------------------------------------- #
def goto(screen: str, sel=None) -> None:
    st.session_state["screen"] = screen
    st.session_state["sel"] = sel


def get_screen():
    return st.session_state.get("screen", "list"), st.session_state.get("sel")


def page_header(title: str, back: bool = True) -> None:
    """子页面标题 + 「← 返回列表」按钮。"""
    if back:
        c1, c2 = st.columns([1, 5])
        if c1.button("← 返回列表", key="nav_back"):
            goto("list")
            st.rerun()
        c2.subheader(title)
    else:
        st.subheader(title)


def show_task(result: dict, title: str = "执行") -> None:
    """按真实任务状态展示执行结果（成功绿 / 失败红）。"""
    if result.get("code") != 200:
        st.error(f"{title}：[{result.get('code')}] {result.get('msg')}")
        return
    data = result.get("data") or {}
    task_id = data.get("task_id")
    if data.get("status") == "成功":
        st.success(f"{title}成功（task_id={task_id}）")
    else:
        reason = (data.get("report") or {}).get("error") or data.get("status")
        st.error(f"{title}失败（task_id={task_id}）：{reason}")
    if data.get("report"):
        with st.expander("执行报告"):
            st.json(data["report"])
    if data.get("run_log"):
        with st.expander("执行日志"):
            st.code(data["run_log"])


def show_batch(result: dict, title: str = "批量执行") -> None:
    """批量/业务级执行结果汇总。"""
    if result.get("code") != 200:
        st.error(f"{title}：[{result.get('code')}] {result.get('msg')}")
        return
    data = result.get("data") or {}
    msg = (f"{title}：共 {data.get('total')}，成功 {data.get('success')}，"
           f"失败 {data.get('failed')}，跳过 {data.get('skipped')}")
    if data.get("failed"):
        st.error(msg)
    else:
        st.success(msg)
    if data.get("items"):
        st.dataframe(data["items"], use_container_width=True)


def env_selector_input(client, key: str, label: str = "执行环境"):
    """执行环境选择：下拉选已有环境（默认取侧栏「当前环境」），或手动填 base_url。

    返回 (env_id, base_url)——两者留其一即可（给 env_id 就用环境的 base_url）。
    """
    envs = client.get("/environments").get("data") or []
    options: dict[str, dict | None] = {f"{e['env_name']}（id={e['id']}）": e for e in envs}
    options["（不使用环境，手动填 base_url）"] = None
    labels = list(options)

    current = st.session_state.get("global_env_id")
    index = 0
    for i, lab in enumerate(labels):
        env = options[lab]
        if env and env["id"] == current:
            index = i
            break

    picked = st.selectbox(label, labels, index=index, key=key)
    env = options[picked]
    if env is None:
        base_url = st.text_input("base_url", key=f"{key}_base_url", placeholder="http://127.0.0.1:8899")
        return None, (base_url.strip() or None)
    return env["id"], None
