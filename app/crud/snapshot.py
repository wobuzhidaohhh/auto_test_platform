"""snapshot_chain / snapshot_node 数据访问。"""
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.db.models.snapshot import SnapshotChain, SnapshotNode


def get_chain(db: Session, chain_id: int) -> SnapshotChain | None:
    return db.get(SnapshotChain, chain_id)


def get_node(db: Session, node_id: int) -> SnapshotNode | None:
    return db.get(SnapshotNode, node_id)


def list_chains(
    db: Session, business_code: str | None = None, skip: int = 0, limit: int = 100
) -> list[SnapshotChain]:
    stmt = select(SnapshotChain).order_by(SnapshotChain.id.desc())
    if business_code:
        stmt = stmt.where(SnapshotChain.business_code == business_code)
    return list(db.scalars(stmt.offset(skip).limit(limit)).all())


def list_versions(db: Session, business_code: str) -> list[SnapshotChain]:
    """同一业务编码的所有版本（按 id 升序）。"""
    stmt = (
        select(SnapshotChain)
        .where(SnapshotChain.business_code == business_code)
        .order_by(SnapshotChain.id.asc())
    )
    return list(db.scalars(stmt).all())


def list_nodes(db: Session, chain_id: int) -> list[SnapshotNode]:
    stmt = (
        select(SnapshotNode)
        .where(SnapshotNode.chain_id == chain_id)
        .order_by(SnapshotNode.sort.asc(), SnapshotNode.id.asc())
    )
    return list(db.scalars(stmt).all())


def count_nodes(db: Session, chain_id: int) -> int:
    return db.scalar(select(func.count()).select_from(SnapshotNode).where(SnapshotNode.chain_id == chain_id)) or 0


def add_chain(db: Session, **kwargs) -> SnapshotChain:
    obj = SnapshotChain(**kwargs)
    db.add(obj)
    db.flush()  # 拿到自增 id
    return obj


def add_node(db: Session, **kwargs) -> SnapshotNode:
    obj = SnapshotNode(**kwargs)
    db.add(obj)
    return obj


def delete_chain(db: Session, chain: SnapshotChain) -> None:
    db.execute(delete(SnapshotNode).where(SnapshotNode.chain_id == chain.id))
    db.delete(chain)
    db.commit()


def commit(db: Session) -> None:
    db.commit()
