"""并发幂等：同一份试印册只留一张准入证，失败重试复用原单不新增。"""
import threading

import pytest
from sqlalchemy import select

from src.business.demo import demo_rows
from src.business.profile import PROFILE
from src.constants.workflow import Stage
from src.models.run import Run
from src.schemas.requests import RunRequest
from src.services import datasets, executor, runs
from src.utils.csv_data import parse_csv, render_csv


@pytest.fixture()
def dataset_id(service):
    columns = PROFILE["columns"]
    csv_text = render_csv(demo_rows(), [field["key"] for field in columns])
    rows = parse_csv(csv_text, columns)
    with service["session"].begin() as db:
        item, created = datasets.save_in(db, "试印册", rows, "analyst@demo.local", audit=False)
        return item.id


def _request(dataset_id, parameter=0.1, label="定位单"):
    return RunRequest(dataset_id=dataset_id, label=label, parameter=parameter)


def test_duplicate_submission_returns_same_run(service, dataset_id):
    first = runs.submit(_request(dataset_id), "analyst@demo.local")
    second = runs.submit(_request(dataset_id, label="再交一次"), "analyst@demo.local")
    assert first["id"] == second["id"]
    with service["session"]() as db:
        assert db.scalar(select(Run).where(Run.dataset_id == dataset_id)) is not None
        assert len(db.scalars(select(Run)).all()) == 1


def test_concurrent_submissions_leave_one_permit(service, dataset_id):
    outcomes = []
    errors = []

    def worker():
        try:
            outcomes.append(runs.submit(_request(dataset_id), "analyst@demo.local")["id"])
        except Exception as exc:  # 唯一索引冲突会转成 409
            errors.append(exc)

    threads = [threading.Thread(target=worker) for _ in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    with service["session"]() as db:
        run_rows = db.scalars(select(Run)).all()
    # 文件级 SQLite 多连接模拟真实数据库：唯一索引兜底，最终只落一张准入证，
    # 输家全部收到 409。
    assert len(run_rows) == 1, "并发提交只允许产生一张准入证"
    assert len(outcomes) + len(errors) == 8
    assert all(getattr(exc, "status_code", None) == 409 for exc in errors)


def test_different_parameter_creates_separate_permit(service, dataset_id):
    first = runs.submit(_request(dataset_id, parameter=0.1), "analyst@demo.local")
    second = runs.submit(_request(dataset_id, parameter=0.05), "analyst@demo.local")
    assert first["id"] != second["id"]
    with service["session"]() as db:
        assert len(db.scalars(select(Run)).all()) == 2


def test_failed_retry_reuses_run_without_new_row(service, dataset_id):
    run = runs.submit(_request(dataset_id), "analyst@demo.local")
    # 手工把准入证置为失败，模拟 worker 多次中断
    with service["session"].begin() as db:
        entity = db.get(Run, run["id"])
        entity.status = Stage.FAILED.value
        entity.error = "boom"
        entity.attempts = 3
    retried = runs.submit(_request(dataset_id, label="重试"), "analyst@demo.local")
    assert retried["id"] == run["id"]
    with service["session"]() as db:
        rows = db.scalars(select(Run)).all()
        assert len(rows) == 1
        assert rows[0].status == Stage.QUEUED.value
        assert rows[0].attempts == 0
        assert rows[0].error is None


def test_worker_executes_and_writes_artifact(service, dataset_id):
    runs.submit(_request(dataset_id), "analyst@demo.local")
    job = executor.claim()
    assert job is not None
    executor.execute(job)
    with service["session"]() as db:
        run = db.scalar(select(Run))
    assert run.status == Stage.SUCCEEDED.value
    assert run.result and run.result["rows"]
    artifact = service["artifacts"] / run.artifact
    assert artifact.is_file()
    content = artifact.read_text(encoding="utf-8")
    assert "tail_flagged" in content  # 尾部触线布尔列已进入导出
    assert "否" in content  # 布尔值渲染为中文是/否
