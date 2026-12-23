"""测试用例库（按业务组织）：业务列表 / 业务详情(功能用例·接口用例分表) / 单条用例 / 新建。

- 功能测试用例：人工执行（表格含 实际结果，可回填）
- 接口测试用例：可自动执行
- 业务级「执行」= 对该业务全部接口用例做一次回归
"""
import math

import pandas as pd
import streamlit as st

from frontend.common import env_selector_input, get_screen, goto, page_header, parse_json, show, show_batch, show_task

BASE_IFACE_COLS = ["用例编号", "规则分组", "关联老逻辑编号", "用例名称", "优先级", "前置条件", "方法", "路径"]


def _clean_cell(value):
    """把 data_editor 空单元格的 NaN 还原成 None。"""
    if value is None:
        return None
    if isinstance(value, float) and math.isnan(value):
        return None
    return value


def _iface_table(ifaces: list[dict]) -> tuple[list[dict], list[str]]:
    """接口用例表：固定列 + 只展示「被测试字段」的入参列 + 预期出参列。"""
    input_cols: list[str] = []
    output_cols: list[str] = []
    for c in ifaces:
        for f in (c.get("input_fields") or []):
            if f not in input_cols:
                input_cols.append(f)
        for f in (c.get("output_fields") or []):
            if f not in output_cols:
                output_cols.append(f)
    rows: list[dict] = []
    for c in ifaces:
        row = {
            "用例编号": c.get("case_no"), "规则分组": c.get("rule_group"),
            "关联老逻辑编号": c.get("legacy_no"), "用例名称": c["case_name"],
            "优先级": c.get("priority"), "前置条件": c.get("precondition"),
            "方法": c.get("method"), "路径": c.get("api_path"),
        }
        body = c.get("request_body") or {}
        for f in input_cols:
            row[f"入参-{f}"] = body.get(f)
        expected = c.get("expect_result") or {}
        for f in output_cols:
            row[f"预期-{f}"] = expected.get(f)
        rows.append(row)
    cols = BASE_IFACE_COLS + [f"入参-{f}" for f in input_cols] + [f"预期-{f}" for f in output_cols]
    return rows, cols


def render_case(client) -> None:
    screen, sel = get_screen()
    if screen == "new":
        _new(client, sel)
    elif screen == "case_detail":
        _case_detail(client, sel)
    elif screen == "detail":
        _detail(client, sel)
    else:
        _list(client)


def _list(client) -> None:
    st.subheader("业务列表")
    c1, c2 = st.columns([4, 1])
    kw = c1.text_input("按业务编码 / 业务名称筛选", key="biz_f")
    if c2.button("＋ 新建业务", key="biz_new"):
        goto("new")
        st.rerun()

    items = client.get("/businesses").get("data") or []
    if kw:
        items = [x for x in items if kw in x["business_code"] or kw in (x["business_name"] or "")]
    env_id, base_url = env_selector_input(client, "biz_env", "执行环境（供「执行」按钮使用）")
    st.caption(f"共 {len(items)} 个业务（「删除」= 级联清理该业务及其用例/链路）")
    if not items:
        st.info("暂无业务：可在「AI 统一入口」生成，或点右上角「＋ 新建业务」")
        return

    header = st.columns([3, 3, 2, 2, 2, 4])
    for col, title in zip(header, ["业务编码", "业务名称", "功能用例", "接口用例", "版本", "操作"]):
        col.markdown(f"**{title}**")
    for it in items:
        cols = st.columns([3, 3, 2, 2, 2, 4])
        cols[0].write(it["business_code"])
        cols[1].write(it["business_name"])
        cols[2].write(it["functional_count"])
        cols[3].write(it["interface_count"])
        cols[4].write(it.get("latest_version") or "-")
        b1, b2, b3 = cols[5].columns(3)
        if b1.button("查看", key=f"biz_open_{it['business_code']}"):
            goto("detail", it["business_code"])
            st.rerun()
        if b2.button("执行", key=f"biz_run_{it['business_code']}"):
            show_batch(client.post("/cases/business-execute", json={
                "business_code": it["business_code"], "env_id": env_id, "base_url": base_url,
            }), f"业务「{it['business_name']}」")
        if b3.button("删除", key=f"biz_del_{it['business_code']}"):
            show(client.delete(f"/businesses/{it['business_code']}/purge"), "删除业务(含用例/链路)")
            st.rerun()


def _detail(client, business_code) -> None:
    biz = client.get(f"/businesses/{business_code}").get("data") or {}
    name = biz.get("business_name") or business_code
    page_header(f"业务用例 · {name}（{business_code}）")
    if biz.get("description"):
        st.caption(biz["description"])

    env_id, base_url = env_selector_input(client, "case_env")
    b1, b2 = st.columns(2)
    if b1.button("▶ 执行整个业务（接口用例回归）", key="biz_d_exec"):
        show_batch(client.post("/cases/business-execute", json={
            "business_code": business_code, "env_id": env_id, "base_url": base_url,
        }), f"业务「{name}」")
    if b2.button("＋ 新建用例", key="biz_d_new"):
        goto("new", business_code)
        st.rerun()

    cases = client.get("/cases", params={"business_code": business_code}).get("data") or []
    funcs = [c for c in cases if c["case_type"] == "functional"]
    ifaces = [c for c in cases if c["case_type"] == "interface"]

    st.divider()
    st.markdown(f"**功能测试用例（人工执行）· {len(funcs)} 条**")
    if funcs:
        st.dataframe([{
            "用例ID": c.get("case_no"), "所属模块": c.get("module"), "功能点": c.get("feature_point"),
            "用例标题": c["case_name"], "前置条件": c.get("precondition"), "操作步骤": c.get("steps"),
            "预期结果": c.get("expected"), "实际结果": c.get("actual"), "优先级": c.get("priority"),
        } for c in funcs], use_container_width=True)
        fmap = {f"{c.get('case_no') or '-'} | {c['case_name']}": c["id"] for c in funcs}
        pick = st.selectbox("选择功能用例回填「实际结果」", list(fmap), key="func_pick")
        current = next(c for c in funcs if c["id"] == fmap[pick])
        actual = st.text_area("实际结果", value=current.get("actual") or "", key="func_actual")
        if st.button("保存实际结果", key="func_save"):
            show(client.put(f"/cases/{fmap[pick]}", json={"actual": actual}), "保存实际结果")
    else:
        st.info("暂无功能测试用例")

    st.divider()
    st.markdown(f"**接口测试用例（可自动执行）· {len(ifaces)} 条**")
    if ifaces:
        rows, cols = _iface_table(ifaces)
        df = pd.DataFrame(rows, columns=cols)
        st.caption("可直接在表格里改「入参-*」「预期-*」，改完点下面的保存")
        edited = st.data_editor(
            df, use_container_width=True, num_rows="fixed",
            disabled=BASE_IFACE_COLS, key=f"iface_editor_{business_code}",
        )
        input_cols = [c for c in cols if c.startswith("入参-")]
        output_cols = [c for c in cols if c.startswith("预期-")]
        if st.button("保存表格修改", key="iface_save"):
            for i, case in enumerate(ifaces):
                row = edited.iloc[i]
                client.put(f"/cases/{case['id']}", json={
                    "request_body": {c[len("入参-"):]: _clean_cell(row.get(c)) for c in input_cols},
                    "expect_result": {c[len("预期-"):]: _clean_cell(row.get(c)) for c in output_cols},
                })
            st.success(f"已保存 {len(ifaces)} 条用例的入参/预期")
            st.rerun()

        imap = {f"{c.get('case_no') or '-'} | {c['case_name']}": c["id"] for c in ifaces}
        pick2 = st.selectbox("选择接口用例", list(imap), key="iface_pick")
        d1, d2 = st.columns(2)
        if d1.button("执行该接口用例", key="iface_exec"):
            show_task(client.post(f"/cases/{imap[pick2]}/execute", json={
                "env_id": env_id, "base_url": base_url,
            }), "执行用例")
        if d2.button("查看用例详情", key="iface_open"):
            goto("case_detail", imap[pick2])
            st.rerun()
    else:
        st.info("暂无接口测试用例")


def _case_detail(client, case_id) -> None:
    c = client.get(f"/cases/{case_id}").get("data") or {}
    page_header(f"用例详情 · {c.get('case_name')}")
    st.write(f"类型：`{c.get('case_type')}`　业务：`{c.get('business_code')}`　"
             f"编号：`{c.get('case_no')}`　模块：`{c.get('module')}`")
    if c.get("case_type") == "functional":
        st.write(f"功能点：{c.get('feature_point') or '-'}　优先级：{c.get('priority') or '-'}")
        st.write("前置条件：", c.get("precondition") or "-")
        st.write("操作步骤：", c.get("steps") or "-")
        st.write("预期结果：", c.get("expected") or "-")
        st.write("实际结果：", c.get("actual") or "-")
        st.info("功能测试用例由测试人员手动执行")
    else:
        st.write(f"接口：`{c.get('method')} {c.get('api_path')}`")
        st.markdown("**请求体**")
        st.json(c.get("request_body"))
        st.markdown("**断言**")
        st.json(c.get("expect_result"))
    if c.get("remark"):
        st.caption(c["remark"])

    st.divider()
    env_id, base_url = env_selector_input(client, "cd_env")
    b1, b2 = st.columns(2)
    if b1.button("执行用例", key="cd_exec"):
        show_task(client.post(f"/cases/{case_id}/execute", json={
            "env_id": env_id, "base_url": base_url,
        }), "执行用例")
    if b2.button("删除用例", key="cd_del"):
        show(client.delete(f"/cases/{case_id}"), "删除")
        goto("list")
        st.rerun()


def _new(client, default_code=None) -> None:
    page_header("新建用例")
    business_code = st.text_input("业务编码", value=default_code or "", key="nc_bc")
    case_type = st.selectbox("用例类型", ["functional", "interface"], key="nc_type")

    in_fields: list[str] = []
    out_fields: list[str] = []
    if case_type == "interface":
        in_text = st.text_input("入参字段(逗号分隔，只填要测的)", key="nc_in_text",
                                placeholder="qty,channel,country")
        out_text = st.text_input("预期出参字段(逗号分隔)", key="nc_out_text",
                                 placeholder="province,city,area,street")
        in_fields = [x.strip() for x in in_text.split(",") if x.strip()]
        out_fields = [x.strip() for x in out_text.split(",") if x.strip()]
        st.caption("下面会自动按你填的字段生成输入框，不用写 JSON")

    with st.form("case_create"):
        case_name = st.text_input("用例名称")
        case_no = st.text_input("用例编号")
        module = st.text_input("所属模块")
        in_values: dict[str, str] = {}
        out_values: dict[str, str] = {}
        if case_type == "functional":
            feature_point = st.text_input("功能点")
            priority = st.text_input("优先级", placeholder="P0/P1/P2")
            precondition = st.text_input("前置条件")
            steps = st.text_area("操作步骤", height=120)
            expected = st.text_area("预期结果", height=100)
            actual = st.text_area("实际结果（人工回填，可空）", height=80)
            api_path = method = None
            rule_group = legacy_no = None
        else:
            rule_group = st.text_input("规则分组")
            legacy_no = st.text_input("关联老逻辑编号")
            priority = st.text_input("优先级")
            api_path = st.text_input("接口路径")
            method = st.text_input("请求方法")
            precondition = st.text_input("前置条件(通道/开关)")
            if in_fields:
                st.markdown("**入参值**")
                for f in in_fields:
                    in_values[f] = st.text_input(f"入参-{f}", key=f"nc_in_{f}")
            if out_fields:
                st.markdown("**预期出参值**")
                for f in out_fields:
                    out_values[f] = st.text_input(f"预期-{f}", key=f"nc_out_{f}")
            steps = expected = actual = None
        remark = st.text_input("备注")
        if st.form_submit_button("保存用例"):
            payload = {
                "case_name": case_name, "case_type": case_type, "business_code": business_code,
                "case_no": case_no or None, "module": module or None,
                "api_path": api_path or None, "method": method or None, "remark": remark or None,
            }
            if case_type == "functional":
                payload.update({"feature_point": feature_point or None, "priority": priority or None,
                                "precondition": precondition or None, "steps": steps or None,
                                "expected": expected or None, "actual": actual or None})
            else:
                payload.update({
                    "rule_group": rule_group or None, "legacy_no": legacy_no or None,
                    "priority": priority or None, "precondition": precondition or None,
                    "input_fields": in_fields or None, "output_fields": out_fields or None,
                    "request_body": in_values or None, "expect_result": out_values or None,
                })
            result = client.post("/cases", json=payload)
            show(result, "新增用例")
            if result.get("code") == 200:
                goto("detail", business_code)
                st.rerun()
