"""SQLAlchemy 2.0 声明式基类。所有 ORM 模型继承自 Base。"""
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """ORM 模型基类。"""
