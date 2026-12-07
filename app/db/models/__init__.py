"""集中注册所有 ORM 模型，供 Base.metadata 使用。

新增模型后记得在此导入，否则 init_db()/create_all 不会建表。
"""
from app.db.models.ai_record import AiGenerationRecord
from app.db.models.business import Business
from app.db.models.case import TestCase
from app.db.models.environment import Environment
from app.db.models.feishu_record import FeishuDocCheckRecord
from app.db.models.script import ScriptInfo
from app.db.models.snapshot import SnapshotChain, SnapshotNode
from app.db.models.task import TaskRecord

__all__ = [
    "Business",
    "Environment",
    "SnapshotChain",
    "SnapshotNode",
    "TestCase",
    "ScriptInfo",
    "TaskRecord",
    "AiGenerationRecord",
    "FeishuDocCheckRecord",
]
