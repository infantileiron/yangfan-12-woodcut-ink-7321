"""Initial schema for a fresh Compose volume."""
from sqlalchemy import inspect, text

from src.models.account import Account
from src.models.audit import Event
from src.models.dataset import Dataset
from src.models.review import Review
from src.models.run import Run

SCHEMA = (Account, Dataset, Run, Review, Event)
IDEMPOTENCY_INDEX = "uq_runs_idempotency_key"


def migrate(engine):
    tables = [model.__table__ for model in SCHEMA]
    Account.metadata.create_all(engine, tables=tables)
    _ensure_idempotency_index(engine)


def _ensure_idempotency_index(engine):
    """老数据卷在初始快照后补建幂等唯一索引（幂等、可重复执行）。"""
    inspector = inspect(engine)
    if "runs" not in inspector.get_table_names():
        return
    if IDEMPOTENCY_INDEX in {index["name"] for index in inspector.get_indexes("runs")}:
        return
    dialect = engine.dialect.name
    if dialect == "mysql":
        ddl = f"CREATE UNIQUE INDEX {IDEMPOTENCY_INDEX} ON runs (idempotency_key)"
    elif dialect == "sqlite":
        # SQLite 的 CREATE INDEX 不支持 IF NOT EXISTS，先查 sqlite_master 兜底。
        with engine.begin() as connection:
            exists = connection.execute(
                text("SELECT 1 FROM sqlite_master WHERE type='index' AND name=:name"),
                {"name": IDEMPOTENCY_INDEX},
            ).scalar()
        if exists:
            return
        ddl = f"CREATE UNIQUE INDEX {IDEMPOTENCY_INDEX} ON runs (idempotency_key)"
    else:  # postgresql 等支持 IF NOT EXISTS 的方言
        ddl = f"CREATE UNIQUE INDEX IF NOT EXISTS {IDEMPOTENCY_INDEX} ON runs (idempotency_key)"
    with engine.begin() as connection:
        connection.execute(text(ddl))
