"""HTTP 端到端：登录、导入、提交去重、执行、漂移清单、签审、交接单。"""
import threading

import pytest
from fastapi.testclient import TestClient

from src.business.demo import demo_rows
from src.business.profile import PROFILE
from src.constants.workflow import Stage
from src.models.run import Run
from src.services import executor, runs
from src.utils.csv_data import render_csv


@pytest.fixture()
def client(service):
    from sqlalchemy import select
    from src.config.settings import Session
    from src.models.account import Account
    from src.utils.passwords import hash_password

    with Session.begin() as db:
        for role, email in (("analyst", "analyst@demo.local"),
                            ("reviewer", "reviewer@demo.local"),
                            ("viewer", "viewer@demo.local")):
            db.add(Account(email=email, role=role, password_hash=hash_password("pw-2026")))
    from src.main import app
    return TestClient(app), service


def _token(client, email):
    response = client.post("/api/auth/login", json={"email": email, "password": "pw-2026"})
    assert response.status_code == 200
    return response.json()["token"]


def _auth(token):
    return {"Authorization": f"Bearer {token}"}


def test_full_workflow_and_duplicate_permit(client):
    app, service = client
    analyst = _token(app, "analyst@demo.local")
    reviewer = _token(app, "reviewer@demo.local")

    columns = [field["key"] for field in PROFILE["columns"]]
    csv_text = render_csv(demo_rows(), columns)
    imported = app.post("/api/datasets", headers=_auth(analyst),
                        json={"name": "试印册", "csv": csv_text}).json()
    dataset_id = imported["id"]

    payload = {"dataset_id": dataset_id, "label": "首单", "parameter": 0.1}
    first = app.post("/api/runs", headers=_auth(analyst), json=payload)
    assert first.status_code == 202
    run_id = first.json()["id"]
    # 两名印工交同一份册：第二次直接返回同一张准入证，不新增
    dup = app.post("/api/runs", headers=_auth(analyst), json=payload)
    assert dup.status_code == 202
    assert dup.json()["id"] == run_id
    with service["session"]() as db:
        assert len(db.query(Run).all()) == 1

    # worker 执行到成功
    job = executor.claim()
    executor.execute(job)
    detail = app.get(f"/api/runs/{run_id}", headers=_auth(analyst)).json()
    assert detail["status"] == Stage.SUCCEEDED.value

    drift = app.get(f"/api/domain/proof-batch-drift/{run_id}", headers=_auth(analyst)).json()
    actions = {b["action"] for b in drift["batches"]}
    assert actions <= {"准予开印", "复测后开印", "批次隔离复测"}
    for batch in drift["batches"]:
        assert len(batch["remeasure_sample_ids"]) < batch["pending_count"]

    # 复核员签发隔离/复测样片
    sample_ids = [row["sample_id"] for row in detail["result"]["rows"]
                  if row["decision"] == "复测墨层"][:3]
    review = app.post(f"/api/runs/{run_id}/review", headers=_auth(reviewer),
                      json={"decision": "approve", "samples": sample_ids, "note": "同意复测后开印"})
    assert review.status_code == 201
    # 重复签审被拒（一单一决定）
    again = app.post(f"/api/runs/{run_id}/review", headers=_auth(reviewer),
                     json={"decision": "hold", "samples": sample_ids, "note": "再次签发"})
    assert again.status_code == 409

    handoff = app.get(f"/api/runs/{run_id}/handoff.csv", headers=_auth(analyst))
    assert handoff.status_code == 200
    assert "tail_flagged" in handoff.text


def test_concurrent_http_submissions_leave_one_run(client):
    app, service = client
    analyst = _token(app, "analyst@demo.local")
    columns = [field["key"] for field in PROFILE["columns"]]
    imported = app.post("/api/datasets", headers=_auth(analyst),
                        json={"name": "并发册", "csv": render_csv(demo_rows(), columns)}).json()
    payload = {"dataset_id": imported["id"], "label": "并发单", "parameter": 0.05}
    statuses = []
    ids = []

    def hit():
        response = app.post("/api/runs", headers=_auth(analyst), json=payload)
        statuses.append(response.status_code)
        if response.status_code == 202:
            ids.append(response.json()["id"])

    threads = [threading.Thread(target=hit) for _ in range(6)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    with service["session"]() as db:
        only_run = db.query(Run).one()
    # 文件级 SQLite 多连接：最终只有一张准入证，赢家 202、输家 409。
    assert ids, "至少应有一个成功提交"
    assert set(ids) == {only_run.id}
    assert all(status in (202, 409) for status in statuses)


def test_viewer_cannot_submit(client):
    app, _ = client
    viewer = _token(app, "viewer@demo.local")
    response = app.post("/api/runs", headers=_auth(viewer),
                        json={"dataset_id": "x" * 36, "label": "越权", "parameter": 0.1})
    assert response.status_code == 403
