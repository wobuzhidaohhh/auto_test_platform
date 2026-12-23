"""快照链路服务：创建 / 新版本 / 回退 / 单节点更新。

版本策略（demo.md §5）：每次更新生成新版本记录，旧版本完整保留，回退不覆盖旧数据。
"""
import re

from sqlalchemy.orm import Session

from app.crud import snapshot as crud
from app.db.models.snapshot import SnapshotChain
from app.schemas.snapshot import ChainCreate, ChainUpdate, NodePatch


def _parse_version(v: str) -> tuple[int, int]:
    m = re.match(r"v?(\d+)\.(\d+)", v or "")
    return (int(m.group(1)), int(m.group(2))) if m else (0, 0)


def next_version(db: Session, business_code: str) -> str:
    versions = [c.version for c in crud.list_versions(db, business_code)]
    if not versions:
        return "v1.0"
    major, minor = max(_parse_version(v) for v in versions)
    return f"v{major}.{minor + 1}"


def _apply_nodes(db: Session, chain: SnapshotChain, nodes: list[dict]) -> None:
    for i, nd in enumerate(nodes, start=1):
        crud.add_node(
            db,
            chain_id=chain.id,
            sort=nd.get("sort") if nd.get("sort") is not None else i,
            api_path=nd["api_path"],
            method=(nd.get("method") or "GET").upper(),
            request_body=nd.get("request_body"),
            param_map=nd.get("param_map"),
            base_url=nd.get("base_url"),
            headers=nd.get("headers"),
            description=nd.get("description"),
        )


def _node_dict(n) -> dict:
    return {
        "sort": n.sort,
        "api_path": n.api_path,
        "method": n.method,
        "request_body": n.request_body,
        "param_map": n.param_map,
        "base_url": getattr(n, "base_url", None),
        "headers": getattr(n, "headers", None),
        "description": n.description,
    }


def create_chain(db: Session, payload: ChainCreate) -> SnapshotChain:
    chain = crud.add_chain(
        db,
        chain_name=payload.chain_name,
        business_code=payload.business_code,
        description=payload.description,
        version=payload.version or next_version(db, payload.business_code),
        create_user=payload.create_user,
    )
    _apply_nodes(db, chain, [n.model_dump() for n in payload.nodes])
    crud.commit(db)
    db.refresh(chain)
    return chain


def _overrides(**kwargs) -> dict:
    return {k: v for k, v in kwargs.items() if v is not None}


def _new_version(db: Session, source: SnapshotChain, nodes: list[dict], **overrides) -> SnapshotChain:
    opts = _overrides(**overrides)
    chain = crud.add_chain(
        db,
        chain_name=opts.get("chain_name", source.chain_name),
        business_code=source.business_code,
        description=opts.get("description", source.description),
        version=next_version(db, source.business_code),
        create_user=opts.get("create_user", source.create_user),
    )
    _apply_nodes(db, chain, nodes)
    crud.commit(db)
    db.refresh(chain)
    return chain


def update_chain(db: Session, chain: SnapshotChain, payload: ChainUpdate) -> SnapshotChain:
    """整条链路覆盖 -> 生成新版本。"""
    return _new_version(
        db,
        chain,
        [n.model_dump() for n in payload.nodes],
        chain_name=payload.chain_name,
        description=payload.description,
        create_user=payload.create_user,
    )


def patch_node(db: Session, chain: SnapshotChain, node_id: int, patch: NodePatch) -> SnapshotChain:
    """仅更新单个受影响节点 -> 生成新版本。"""
    target = crud.get_node(db, node_id)
    if target is None or target.chain_id != chain.id:
        raise ValueError(f"节点不存在或不属于该链路: node_id={node_id}")
    changes = patch.model_dump(exclude_unset=True)
    nodes = []
    for n in crud.list_nodes(db, chain.id):
        d = _node_dict(n)
        if n.id == node_id:
            d.update(changes)
        nodes.append(d)
    return _new_version(db, chain, nodes)


def rollback(db: Session, chain: SnapshotChain) -> SnapshotChain:
    """回退到该版本 -> 以此为内容生成新版本（不覆盖旧数据）。"""
    return _new_version(db, chain, [_node_dict(n) for n in crud.list_nodes(db, chain.id)])
