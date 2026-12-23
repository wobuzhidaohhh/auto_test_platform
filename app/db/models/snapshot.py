"""snapshot_chain 快照链路主表 / snapshot_node 快照链路节点表。"""
from datetime import datetime

from sqlalchemy import DateTime, Index, Integer, String, text
from sqlalchemy.dialects.mysql import BIGINT, JSON
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class SnapshotChain(Base):
    """快照链路主表：一条业务链路（如 采购->入库->出库）作为一个整体存储。"""

    __tablename__ = "snapshot_chain"
    __table_args__ = (
        Index("idx_business_code", "business_code"),
        Index("idx_bc_version", "business_code", "version"),
        {"comment": "快照链路主表"},
    )

    id: Mapped[int] = mapped_column(
        BIGINT(unsigned=True), primary_key=True, autoincrement=True, comment="主键id"
    )
    chain_name: Mapped[str] = mapped_column(String(100), nullable=False, comment="链路名称")
    business_code: Mapped[str] = mapped_column(String(64), nullable=False, comment="业务编码(英文唯一键)")
    description: Mapped[str | None] = mapped_column(String(500), nullable=True, comment="链路描述")
    version: Mapped[str] = mapped_column(
        String(20), nullable=False, server_default=text("'v1.0'"), comment="版本号"
    )
    create_user: Mapped[str | None] = mapped_column(String(50), nullable=True, comment="创建人")
    create_time: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=text("CURRENT_TIMESTAMP"), comment="创建时间"
    )


class SnapshotNode(Base):
    """快照链路节点表：链路中的一个接口步骤。"""

    __tablename__ = "snapshot_node"
    __table_args__ = (
        Index("idx_chain_id", "chain_id"),
        Index("idx_chain_sort", "chain_id", "sort"),
        {"comment": "快照链路节点表"},
    )

    id: Mapped[int] = mapped_column(
        BIGINT(unsigned=True), primary_key=True, autoincrement=True, comment="主键id"
    )
    chain_id: Mapped[int] = mapped_column(
        BIGINT(unsigned=True), nullable=False, comment="所属快照链路id(snapshot_chain.id)"
    )
    sort: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("0"), comment="节点顺序(执行顺序，从小到大)"
    )
    api_path: Mapped[str] = mapped_column(
        String(255), nullable=False, comment="接口路径(如 /api/{order_id}/audit)"
    )
    method: Mapped[str] = mapped_column(String(10), nullable=False, comment="请求方法(GET/POST/PUT/DELETE)")
    request_body: Mapped[dict | None] = mapped_column(JSON, nullable=True, comment="请求体(json)")
    param_map: Mapped[dict | None] = mapped_column(JSON, nullable=True, comment="上下游参数映射(json)")
    base_url: Mapped[str | None] = mapped_column(
        String(255), nullable=True, comment="节点自定义域名(留空用链路/环境的)；支持跨域链路"
    )
    headers: Mapped[dict | None] = mapped_column(
        JSON, nullable=True, comment="节点自定义请求头(与链路头合并)"
    )
    description: Mapped[str | None] = mapped_column(String(500), nullable=True, comment="节点描述")
