"""测试夹具：用内存 SQLite 替换 MySQL，用假 Redis 替换队列，零外部依赖。"""
import os
import sys
from collections import deque
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

# settings 在导入期读取环境变量，测试在任何业务模块导入前先注入占位值。
os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ.setdefault("REDIS_URL", "redis://localhost:6379/0")
os.environ.setdefault("JWT_SECRET", "test-secret")
os.environ.setdefault("JWT_ISSUER", "test-issuer")


class FakeRedis:
    def __init__(self):
        self.queue = deque()

    def pipeline(self):
        return self

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def lpush(self, key, value):
        self.queue.appendleft(value)

    def ltrim(self, key, start, end):
        keep = list(self.queue)[start:end + 1]
        self.queue = deque(keep)

    def execute(self):
        return []

    def brpop(self, key, timeout=0):
        return None

    def ping(self):
        return True


@pytest.fixture()
def service(monkeypatch, tmp_path):
    from migrations import bootstrap
    from src.config import settings

    # 文件级 SQLite：每个会话拿到独立底层连接，才能正确模拟 MySQL 多连接并发；
    # 内存库 + StaticPool 单连接被多线程驱动会触发 sqlite3 驱动级错乱。
    db_path = tmp_path / "workbench.sqlite"
    engine = create_engine(
        f"sqlite:///{db_path}",
        connect_args={"check_same_thread": False, "timeout": 30},
    )
    session = sessionmaker(engine, expire_on_commit=False)
    fake_redis = FakeRedis()
    monkeypatch.setattr(settings, "engine", engine)
    monkeypatch.setattr(settings, "Session", session)
    monkeypatch.setattr(settings, "redis", fake_redis)
    monkeypatch.setattr(settings, "ARTIFACTS", tmp_path)
    bootstrap.migrate(engine)

    # 其他模块在导入时绑定了 Session/redis/ARTIFACTS，需要同步替换。
    from src.services import audit, auth, datasets, executor, exports, reviews, runs
    for module in (datasets, executor, exports, reviews, runs, auth, audit):
        if hasattr(module, "Session"):
            monkeypatch.setattr(module, "Session", session)
    monkeypatch.setattr(runs, "redis", fake_redis)
    monkeypatch.setattr(executor, "ARTIFACTS", tmp_path)
    return {"session": session, "engine": engine, "redis": fake_redis, "artifacts": tmp_path}
