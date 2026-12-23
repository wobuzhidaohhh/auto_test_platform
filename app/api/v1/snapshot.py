"""长链路快照模块接口（整条链路存储 + 断点执行 + 版本回退）。"""
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.crud import snapshot as crud
from app.db.session import get_db
from app.schemas.common import fail, ok
from app.schemas.snapshot import (
    ChainCreate,
    ChainExecuteIn,
    ChainListItem,
    ChainUpdate,
    NodeItem,
    NodePatch,
)
from app.services import snapshot_service as service
from app.services import task_service
from app.services.http_engine import StepSpec

router = APIRouter(tags=["snapshot 长链路快照"])


def _list_item(chain, node_count: int) -> dict:
    return ChainListItem(
        id=chain.id,
        chain_name=chain.chain_name,
        business_code=chain.business_code,
        description=chain.description,
        version=chain.version,
        create_user=chain.create_user,
        create_time=chain.create_time,
        node_count=node_count,
    ).model_dump(mode="json")


def _detail(chain, db: Session) -> dict:
    nodes = crud.list_nodes(db, chain.id)
    data = _list_item(chain, len(nodes))
    data["nodes"] = [NodeItem.model_validate(n).model_dump(mode="json") for n in nodes]
    return data


@router.post("/snapshots", summary="新建快照链路(整条链路整体存储)")
def create_snapshot(payload: ChainCreate, db: Session = Depends(get_db)):
    if not payload.nodes:
        return fail("链路至少需要一个节点", code=400)
    chain = service.create_chain(db, payload)
    return ok(_detail(chain, db))


@router.get("/snapshots", summary="快照链路列表")
def list_snapshots(
    business_code: str | None = Query(None, description="按业务编码筛选"),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    db: Session = Depends(get_db),
):
    rows = crud.list_chains(db, business_code=business_code, skip=skip, limit=limit)
    return ok([_list_item(c, crud.count_nodes(db, c.id)) for c in rows])


@router.get("/snapshots/{chain_id}", summary="快照链路详情(含节点)")
def get_snapshot(chain_id: int, db: Session = Depends(get_db)):
    chain = crud.get_chain(db, chain_id)
    if not chain:
        raise HTTPException(404, f"快照链路不存在: id={chain_id}")
    return ok(_detail(chain, db))


@router.get("/snapshots/{chain_id}/versions", summary="同一业务编码的所有版本")
def list_versions(chain_id: int, db: Session = Depends(get_db)):
    chain = crud.get_chain(db, chain_id)
    if not chain:
        raise HTTPException(404, f"快照链路不存在: id={chain_id}")
    rows = crud.list_versions(db, chain.business_code)
    return ok([_list_item(c, crud.count_nodes(db, c.id)) for c in rows])


@router.put("/snapshots/{chain_id}", summary="整条链路覆盖(生成新版本)")
def update_snapshot(chain_id: int, payload: ChainUpdate, db: Session = Depends(get_db)):
    chain = crud.get_chain(db, chain_id)
    if not chain:
        raise HTTPException(404, f"快照链路不存在: id={chain_id}")
    if not payload.nodes:
        return fail("链路至少需要一个节点", code=400)
    new_chain = service.update_chain(db, chain, payload)
    return ok(_detail(new_chain, db))


@router.patch("/snapshots/{chain_id}/nodes/{node_id}", summary="仅更新单个节点(生成新版本)")
def patch_snapshot_node(
    chain_id: int, node_id: int, payload: NodePatch, db: Session = Depends(get_db)
):
    chain = crud.get_chain(db, chain_id)
    if not chain:
        raise HTTPException(404, f"快照链路不存在: id={chain_id}")
    try:
        new_chain = service.patch_node(db, chain, node_id, payload)
    except ValueError as exc:
        return fail(str(exc), code=400)
    return ok(_detail(new_chain, db))


@router.post("/snapshots/{chain_id}/rollback", summary="回退到该版本(生成新版本)")
def rollback_snapshot(chain_id: int, db: Session = Depends(get_db)):
    chain = crud.get_chain(db, chain_id)
    if not chain:
        raise HTTPException(404, f"快照链路不存在: id={chain_id}")
    new_chain = service.rollback(db, chain)
    return ok(_detail(new_chain, db))


@router.post("/snapshots/{chain_id}/execute", summary="执行链路(支持 stop_step 断点)")
def execute_snapshot(chain_id: int, payload: ChainExecuteIn, db: Session = Depends(get_db)):
    chain = crud.get_chain(db, chain_id)
    if not chain:
        raise HTTPException(404, f"快照链路不存在: id={chain_id}")
    nodes = crud.list_nodes(db, chain_id)
    if payload.stop_step:
        nodes = nodes[: payload.stop_step]
    if not nodes:
        return fail("链路没有可执行节点", code=400)
    specs = [
        StepSpec(
            api_path=n.api_path,
            method=n.method,
            request_body=n.request_body,
            param_map=n.param_map,
            headers=n.headers,
            base_url=n.base_url,
            description=n.description,
        )
        for n in nodes
    ]
    try:
        record = task_service.execute_task(
            db,
            task_type="snapshot",
            rel_id=chain_id,
            specs=specs,
            env_id=payload.env_id,
            base_url=payload.base_url,
            headers=payload.headers,
            timeout=payload.timeout,
            stop_on_fail=payload.stop_on_fail,
            allow_empty_base=True,
        )
    except ValueError as exc:
        return fail(str(exc), code=400)
    return ok({
        "task_id": record.id,
        "status": record.status,
        "executed_steps": len(specs),
        "report": record.report,
        "run_log": record.run_log,
    })


@router.delete("/snapshots/{chain_id}", summary="删除链路及其节点")
def delete_snapshot(chain_id: int, db: Session = Depends(get_db)):
    chain = crud.get_chain(db, chain_id)
    if not chain:
        raise HTTPException(404, f"快照链路不存在: id={chain_id}")
    crud.delete_chain(db, chain)
    return ok(True, msg="删除成功")
