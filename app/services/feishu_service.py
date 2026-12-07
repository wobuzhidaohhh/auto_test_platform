"""飞书文档巡检服务：变更识别 + 匹配受影响项 + 人工确认更新/忽略。

流程（demo.md §7）：
拉取文档 -> 与上一次存档对比 -> AI 识别变更 -> 按 method-path 匹配同业务下的
快照节点/用例 -> 写巡检记录(待处理) -> 人工选择更新方案 -> 更新库(快照升版本)。
"""
from sqlalchemy.orm import Session

from app.crud import case as case_crud
from app.crud import feishu_record as record_crud
from app.crud import snapshot as snap_crud
from app.db.models.case import TestCase
from app.db.models.feishu_record import FeishuDocCheckRecord
from app.schemas.case import CaseUpdate
from app.schemas.snapshot import ChainUpdate, NodeIn
from app.services import ai_client, feishu_client, snapshot_service


def _key(method: str | None, api_path: str | None) -> str:
    return f"{(method or '').upper()}-{api_path}"


def _case_dict(case: TestCase) -> dict:
    return {
        "case_name": case.case_name,
        "case_type": case.case_type,
        "api_path": case.api_path,
        "method": case.method,
        "request_body": case.request_body,
        "expect_result": case.expect_result,
    }


def run_check(
    db: Session,
    business_code: str,
    doc_url: str,
    create_user: str | None = None,
    mock_new_content: str | None = None,
) -> FeishuDocCheckRecord:
    """触发一次巡检。"""
    new_content = feishu_client.fetch_doc_content(doc_url, mock_new_content)
    last = record_crud.get_last(db, business_code, doc_url)
    old_content = last.new_doc_content if last else ""

    analysis = ai_client.analyze_doc_change(business_code, old_content or "", new_content)
    affected_apis = analysis["affected_api_list"]

    # 匹配受影响快照链路（取该业务编码的最新版本链路）
    versions = snap_crud.list_versions(db, business_code)
    latest_chain = versions[-1] if versions else None
    affected_chain_ids: list[int] = []
    if latest_chain and affected_apis:
        nodes = snap_crud.list_nodes(db, latest_chain.id)
        if any(_key(n.method, n.api_path) in affected_apis for n in nodes):
            affected_chain_ids.append(latest_chain.id)

    # 匹配受影响用例
    affected_case_ids: list[int] = []
    for case in case_crud.list_all(db, business_code=business_code, case_type="interface"):
        if case.api_path and _key(case.method, case.api_path) in affected_apis:
            affected_case_ids.append(case.id)

    return record_crud.create(
        db,
        business_code=business_code,
        doc_url=doc_url,
        old_doc_content=old_content,
        new_doc_content=new_content,
        change_detail=analysis["change_detail"],
        affected_api_list=affected_apis,
        affected_snapshot_ids=affected_chain_ids,
        affected_case_ids=affected_case_ids,
        check_status="待处理",
        create_user=create_user,
    )


def confirm(db: Session, record: FeishuDocCheckRecord, mode: str = "partial", create_user: str | None = None) -> dict:
    """按方案更新：all 整条链路覆盖 / partial 仅更新受影响项，快照自动升版本。"""
    business_code = record.business_code
    affected_apis = record.affected_api_list or []
    affected_chain_ids = record.affected_snapshot_ids or []
    affected_case_ids = record.affected_case_ids or []
    updated = {"chain_new_ids": [], "case_updated_ids": []}

    if mode == "all":
        for cid in affected_chain_ids:
            chain = snap_crud.get_chain(db, cid)
            if not chain:
                continue
            nodes = [NodeIn(**n) for n in ai_client.regenerate_chain(business_code)["nodes"]]
            new_chain = snapshot_service.update_chain(db, chain, ChainUpdate(nodes=nodes))
            updated["chain_new_ids"].append(new_chain.id)
        for case in case_crud.list_all(db, business_code=business_code, case_type="interface"):
            case_crud.update(db, case, CaseUpdate(**ai_client.regenerate_case(business_code, _case_dict(case))))
            updated["case_updated_ids"].append(case.id)
    else:
        for cid in affected_chain_ids:
            chain = snap_crud.get_chain(db, cid)
            if not chain:
                continue
            nodes_in: list[NodeIn] = []
            for n in snap_crud.list_nodes(db, chain.id):
                if _key(n.method, n.api_path) in affected_apis:
                    regen = ai_client.regenerate_node(business_code, n.api_path, n.method)
                    nodes_in.append(NodeIn(sort=n.sort, **regen))
                else:
                    nodes_in.append(NodeIn(
                        sort=n.sort, api_path=n.api_path, method=n.method,
                        request_body=n.request_body, param_map=n.param_map, description=n.description,
                    ))
            new_chain = snapshot_service.update_chain(db, chain, ChainUpdate(nodes=nodes_in))
            updated["chain_new_ids"].append(new_chain.id)
        for cid in affected_case_ids:
            case = case_crud.get(db, cid)
            if not case:
                continue
            case_crud.update(db, case, CaseUpdate(**ai_client.regenerate_case(business_code, _case_dict(case))))
            updated["case_updated_ids"].append(case.id)

    record_crud.update(db, record, check_status="已确认更新")
    return updated


def ignore(db: Session, record: FeishuDocCheckRecord) -> FeishuDocCheckRecord:
    return record_crud.update(db, record, check_status="忽略")
