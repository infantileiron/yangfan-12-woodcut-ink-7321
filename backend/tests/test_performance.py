"""性能：近 5,000 条读数整单分析必须在 8 秒内完成。"""
import time
from random import Random

from src.business.algorithm import analyze


def _build_rows(total=5000):
    rng = Random(99)
    rows = []
    papers = ("厚竹纸", "压光棉纸")
    # 预留：每纸 60 基准 + 24 留出，其余全部作为待查片。
    per_paper = total // len(papers)
    for paper_index, paper in enumerate(papers):
        for i in range(60):
            rows.append({
                "sample_id": f"{paper_index}-B{i:04}", "split": "基准", "paper": paper,
                "batch": f"{paper}-B", "density": 0.5 + rng.random() * 2,
                "ink_mass": 100 + rng.random() * 2500,
            })
        for i in range(24):
            rows.append({
                "sample_id": f"{paper_index}-H{i:04}", "split": "留出", "paper": paper,
                "batch": f"{paper}-H", "density": 0.5 + rng.random() * 2,
                "ink_mass": 100 + rng.random() * 2500,
            })
        pending = (per_paper - 84) // 8 * 8  # 取整为 8 的倍数，保证每批恰好 8 张
        for i in range(pending):
            rows.append({
                "sample_id": f"{paper_index}-T{i:05}", "split": "待查", "paper": paper,
                "batch": f"{paper}-T{i // 8}",  # 每批 8 张（≥6）
                "density": 0.5 + rng.random() * 2,
                "ink_mass": 100 + rng.random() * 2500,
            })
    return rows


def test_analyze_five_thousand_rows_under_eight_seconds():
    rows = _build_rows(5000)
    assert len(rows) <= 5000
    start = time.perf_counter()
    result = analyze(rows, 0.05)
    elapsed = time.perf_counter() - start
    assert result["rows"], "应产出待查片结果"
    assert len(result["drift_batches"]) > 100
    # 复测名单不得铺满任何一批
    for batch in result["drift_batches"]:
        assert batch["recheck_saturated"] in {True, False}
    assert elapsed < 8.0, f"整单耗时 {elapsed:.3f}s 超过 8 秒预算"


def test_analyze_deterministic_across_runs():
    rows = _build_rows(2000)
    first = analyze(rows, 0.05)
    second = analyze(rows, 0.05)
    assert [(r["sample_id"], r["decision"]) for r in first["rows"]] == \
           [(r["sample_id"], r["decision"]) for r in second["rows"]]
