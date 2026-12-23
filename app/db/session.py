"""SQLAlchemy 引擎 / 会话 / 连接自检。

对外提供：
    engine         : 全局引擎
    SessionLocal   : 会话工厂
    get_db()       : FastAPI 依赖（每请求一个会话）
    check_connection(): 探测数据库连通性
    init_db()      : 按 ORM 模型创建缺失的表
"""
from collections.abc import Generator

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings

engine = create_engine(
    settings.database_url,
    echo=settings.DB_ECHO,
    pool_pre_ping=True,   # 取连接前先 ping，避免 MySQL 8 小时断连
    pool_recycle=90,      # 本机 wait_timeout=120s；比它小，超时就换新连接，避免长任务(如漏测分析)写库时连接已死
    future=True,
)

SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    autocommit=False,
    expire_on_commit=False,
)


def get_db() -> Generator[Session, None, None]:
    """FastAPI 依赖：每个请求一个数据库会话。"""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def check_connection() -> tuple[bool, str]:
    """探测数据库连通性，返回 (是否成功, 说明文本)。"""
    try:
        with engine.connect() as conn:
            version = conn.execute(text("SELECT VERSION()")).scalar_one()
        return True, f"连接成功，MySQL 版本: {version}"
    except Exception as exc:  # noqa: BLE001
        return False, f"连接失败: {exc}"


def init_db() -> None:
    """按 ORM 模型创建缺失的表（已存在则跳过，不会删数据）。"""
    from app.db.base import Base
    import app.db.models  # noqa: F401  确保所有模型注册到 metadata

    Base.metadata.create_all(bind=engine)
