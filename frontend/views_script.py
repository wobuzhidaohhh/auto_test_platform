"""回归脚本：列表 / 详情（含执行）/ 新增。

三种脚本来源：
- text：单文件代码（粘贴或上传 .py）；接口脚本按 pytest 跑、UI 脚本按 python 跑；
- path：本地项目目录 + 入口命令（改完代码即可再次执行，最方便）；
- git ：仓库地址(可 #分支) + 入口命令（平台 clone 后执行）。
"""
import streamlit as st

from frontend.common import (
    env_selector_input,
    get_screen,
    goto,
    page_header,
    parse_env_vars,
    parse_json,
    show,
    show_task,
)


def render_script(client) -> None:
    screen, sel = get_screen()
    if screen == "new":
        _new(client)
    elif screen == "detail":
        _detail(client, sel)
    else:
        _list(client)


def _list(client) -> None:
    st.subheader("回归脚本管理")
    c1, c2 = st.columns([4, 1])
    c1.caption("接口/UI 回归脚本分开管理；执行结果在「执行记录」里查看")
    if c2.button("＋ 新增脚本", key="sc_new"):
        goto("new")
        st.rerun()

    tab_if, tab_ui = st.tabs(["接口回归脚本（interface）", "UI回归脚本（ui）"])
    _table(client, tab_if, "interface")
    _table(client, tab_ui, "ui")


def _table(client, container, script_type: str) -> None:
    with container:
        items = client.get("/scripts", params={"script_type": script_type}).get("data") or []
        if not items:
            st.info("暂无脚本，点右上角「＋ 新增脚本」")
            return
        st.caption(f"共 {len(items)} 个")
        header = st.columns([3, 1, 3, 3])
        for col, title in zip(header, ["脚本名称", "来源", "备注", "操作"]):
            col.markdown(f"**{title}**")
        for it in items:
            cols = st.columns([3, 1, 3, 3])
            cols[0].write(it["script_name"])
            cols[1].write(it.get("script_source") or "text")
            cols[2].write(it.get("remark") or "-")
            b1, b2 = cols[3].columns(2)
            if b1.button("查看", key=f"sc_open_{script_type}_{it['id']}"):
                goto("detail", it["id"])
                st.rerun()
            if b2.button("删除", key=f"sc_del_{script_type}_{it['id']}"):
                show(client.delete(f"/scripts/{it['id']}"), "删除脚本")
                st.rerun()


def _detail(client, script_id) -> None:
    s = client.get(f"/scripts/{script_id}").get("data") or {}
    page_header(f"脚本详情 · {s.get('script_name')}")
    st.write(f"类型：`{s.get('script_type')}`　来源：`{s.get('script_source')}`　"
             f"定时表达式：`{s.get('cron_expr') or '-'}`")
    if s.get("remark"):
        st.caption(s["remark"])

    if (s.get("script_source") or "text") == "text":
        st.markdown("**脚本内容**")
        st.code(s.get("script_content") or "", language="python")
    else:
        st.markdown("**项目执行配置**")
        st.write(f"项目/仓库：`{s.get('work_dir')}`")
        st.write(f"入口命令：`{s.get('run_command')}`")
        if s.get("setup_command"):
            st.write(f"执行前命令：`{s['setup_command']}`")
        if s.get("report_glob"):
            st.write(f"产物收集：`{s['report_glob']}`")
        st.markdown("**额外环境变量**")
        st.json(s.get("env_vars"))
        with st.expander("✏️ 编辑执行配置（含额外环境变量）"):
            with st.form(f"sc_edit_{script_id}"):
                e_work = st.text_input("项目目录 / git 仓库地址", value=s.get("work_dir") or "")
                e_run = st.text_input("入口命令", value=s.get("run_command") or "")
                e_setup = st.text_input("执行前命令（可选）", value=s.get("setup_command") or "")
                cur_env = s.get("env_vars") or {}
                env_text = "\n".join(f"{k}={v}" for k, v in cur_env.items())
                e_env = st.text_area("额外环境变量（每行 KEY=VALUE，或 JSON）", value=env_text, height=120)
                e_glob = st.text_input("产物收集（可选）", value=s.get("report_glob") or "")
                e_remark = st.text_input("备注", value=s.get("remark") or "")
                if st.form_submit_button("保存修改"):
                    show(client.put(f"/scripts/{script_id}", json={
                        "work_dir": e_work or None, "run_command": e_run or None,
                        "setup_command": e_setup or None, "env_vars": parse_env_vars(e_env),
                        "report_glob": e_glob or None, "remark": e_remark or None,
                    }), "保存修改")

    st.divider()
    st.caption("真实执行：text=单文件(pytest/python)；path/git=项目级(入口命令)。"
               "环境会注入 TEST_BASE_URL / TEST_HEADERS / TEST_ENV_ID 给脚本。"
               "执行后报告会存到项目根目录 data/artifacts/（见报告里的 artifacts[].saved）。")
    env_id, _ = env_selector_input(client, "sc_d_env")
    b1, b2 = st.columns(2)
    if b1.button("执行脚本", key="sc_d_exec"):
        show_task(client.post(f"/scripts/{script_id}/execute",
                              json={"env_id": env_id}, timeout=330), "执行脚本")
    if b2.button("删除脚本", key="sc_d_del"):
        show(client.delete(f"/scripts/{script_id}"), "删除")
        goto("list")
        st.rerun()


def _new(client) -> None:
    page_header("新增脚本")
    source = st.selectbox(
        "脚本来源", ["text", "path", "git"], key="sc_src",
        format_func=lambda x: {"text": "text 单文件代码（粘贴/上传 .py）",
                               "path": "path 本地项目目录（推荐，改完即执行）",
                               "git": "git 仓库（clone 后执行）"}[x],
    )
    if source == "text":
        _new_text(client)
    else:
        _new_project(client, source)


def _new_text(client) -> None:
    up = st.file_uploader("或上传脚本文件（.py，可选）", type=["py"], key="sc_file")
    if up is not None:
        st.caption(f"已选择：{up.name}（{up.size} 字节）")
    default_content = (up.getvalue().decode("utf-8", "ignore") if up is not None
                       else "def test_demo():\n    assert True\n")
    with st.form("sc_create"):
        name = st.text_input("脚本名称")
        stype = st.selectbox("脚本类型", ["interface", "ui"])
        content = st.text_area("脚本内容", value=default_content, height=200)
        st.caption("接口脚本=pytest 风格（def test_xx）；UI 脚本=Playwright Python 脚本。"
                   "可用 os.environ['TEST_BASE_URL'] 取环境地址。")
        cron = st.text_input("定时表达式（二期，可空）")
        remark = st.text_input("备注")
        if st.form_submit_button("保存脚本"):
            result = client.post("/scripts", json={
                "script_name": name, "script_type": stype, "script_content": content,
                "script_source": "text", "cron_expr": cron or None, "remark": remark or None,
            })
            show(result, "新增脚本")
            if result.get("code") == 200:
                goto("detail", result["data"]["id"])
                st.rerun()


def _new_project(client, source: str) -> None:
    st.caption("path：直接执行你电脑上的项目目录（改完代码即可再次执行，最方便）；"
               "git：填仓库地址（可加 #分支），平台 clone 到临时目录后执行。")
    placeholder_dir = (r"D:\address_api" if source == "path"
                       else "https://git.example.com/qa/address_api.git#main")
    with st.form("sc_create_project"):
        name = st.text_input("脚本名称")
        stype = st.selectbox("脚本类型", ["interface", "ui"])
        work_dir = st.text_input("项目目录 / git 仓库地址", placeholder=placeholder_dir)
        run_command = st.text_input("入口命令", value="python -m pytest -q",
                                    placeholder="如 python -m address_policy.case_runner --all --report")
        setup_command = st.text_input("执行前命令（可选）", placeholder="如 pip install -r requirements.txt")
        env_vars = st.text_area(
            "额外环境变量（可选，两种写法都行）", height=110,
            placeholder='AUTH_TOKEN=你的token\nBUSINESS_ID=1\n\n或者 JSON： {"AUTH_TOKEN": "xxx", "BUSINESS_ID": "1"}',
        )
        report_glob = st.text_input("产物收集（可选）", placeholder="如 reports/*.json")
        cron = st.text_input("定时表达式（二期，可空）")
        remark = st.text_input("备注")
        st.caption("环境（执行时选择）会自动注入 TEST_BASE_URL / TEST_HEADERS / TEST_ENV_ID。")
        if st.form_submit_button("保存脚本"):
            result = client.post("/scripts", json={
                "script_name": name, "script_type": stype, "script_source": source,
                "work_dir": work_dir or None, "run_command": run_command or None,
                "setup_command": setup_command or None, "env_vars": parse_env_vars(env_vars),
                "report_glob": report_glob or None, "cron_expr": cron or None,
                "remark": remark or None,
            })
            show(result, "新增脚本")
            if result.get("code") == 200:
                goto("detail", result["data"]["id"])
                st.rerun()
