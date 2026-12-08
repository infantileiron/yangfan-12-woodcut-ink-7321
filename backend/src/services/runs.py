import logging

from fastapi import HTTPException
from redis.exceptions import RedisError
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from src.business.profile import PROFILE
from src.config.settings import ARTIFACTS, Session, redis
from src.constants.workflow import Stage
from src.models.run import Run
from src.schemas.resources import run_view
from src.services import datasets
from src.services.audit import record
from src.utils.idempotency import run_idempotency_key

WAKE_KEY = "workbench:wake"
logger = logging.getLogger(__name__)


def require(db, run_id):
    run = db.get(Run, run_id)
    if run is None:
        raise HTTPException(404, "计算单不存在。")
    return run


def list_runs():
    with Session() as db:
        return [run_view(run) for run in db.scalars(select(Run).order_by(Run.created_at.desc(), Run.id.desc()))]


def _wake(run_id):
    try:
        with redis.pipeline() as commands:
            commands.lpush(WAKE_KEY, run_id)
            commands.ltrim(WAKE_KEY, 0, 99)
            commands.execute()
    except RedisError:
        # 唤醒信号丢失时 worker 仍会轮询数据库，不影响正确性。
        logger.warning("Redis wake signal failed for %s. Worker will poll the database.", run_id)


def submit(body, actor):
    control = PROFILE["parameter"]
    if not control["min"] <= body.parameter <= control["max"]:
        raise HTTPException(422, f"「{control['label']}」超出允许范围。")
    key = run_idempotency_key(body.dataset_id, body.parameter)
    try:
        with Session.begin() as db:
            datasets.require(db, body.dataset_id)
            existing = db.scalar(select(Run).where(Run.idempotency_key == key).with_for_update())
            if existing is not None:
                if existing.status == Stage.FAILED.value:
                    # 重试：重置原准入证而不是新增一张。
                    if existing.artifact:
                        (ARTIFACTS / existing.artifact).unlink(missing_ok=True)
                    existing.status = Stage.QUEUED.value
                    existing.label = body.label
                    existing.actor = actor
                    existing.result = None
                    existing.artifact = None
                    existing.error = None
                    existing.lease = None
                    existing.attempts = 0
                    existing.started_at = None
                    existing.finished_at = None
                    record(db, actor, "run_retried", existing.id)
                    run_id = existing.id
                else:
                    # 已在排队、运行或成功：同一份试印册只保留这一张准入证。
                    return run_view(existing)
            else:
                run = Run(
                    dataset_id=body.dataset_id, label=body.label, parameter=body.parameter,
                    actor=actor, idempotency_key=key,
                )
                db.add(run)
                db.flush()
                record(db, actor, "run_queued", run.id)
                run_id = run.id
            response = run_view(db.get(Run, run_id))
    except HTTPException:
        raise
    except SQLAlchemyError as exc:
        # 并发首提的唯一索引兜底（IntegrityError），以及连接/事务级并发冲突
        # （如 SQLite 单连接测试后端的事务嵌套）统一按冲突处理。
        # 生产 MySQL 每连接独立事务，主要由唯一索引在 flush 时兜底。
        logger.warning("提交计算单遇到数据库冲突：%s", exc)
        raise HTTPException(409, "同一份试印册的准入证已在处理中，请勿重复提交。") from exc
    _wake(run_id)
    return response
