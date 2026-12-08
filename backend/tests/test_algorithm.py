"""端到端业务口径：小基准册、复测上限、6 张同刻度、三态批次结论。"""
import pytest

from src.business.algorithm import analyze
from src.business.drift import ACTION_APPROVE, ACTION_ISOLATE, ACTION_RECHECK
from src.business.handoff import drift_checklist


def _row(sample_id, split, paper, batch, density, ink_mass):
    return {
        "sample_id": sample_id, "split": split, "paper": paper, "batch": batch,
        "density": round(float(density), 3), "ink_mass": round(float(ink_mass), 3),
    }


def _dataset(paper="厚竹纸", ref_n=30, holdout_n=12, pending=None, batches=None):
    """生成一份纸面数据。pending/batches 给出待查片（批名 -> (density, ink) 列表）。"""
    rows = []
    for i in range(ref_n):
        rows.append(_row(f"{paper}-B{i:02}", "基准", paper, f"{paper}-BATCH-B",
                         1.0 + i * 0.04, 200 + i * 20))
    for i in range(holdout_n):
        rows.append(_row(f"{paper}-H{i:02}", "留出", paper, f"{paper}-BATCH-H",
                         1.0 + i * 0.08, 200 + i * 40))
    pending = pending or {}
    batches = batches or {"P1": pending}
    for batch, points in batches.items():
        for index, (density, ink) in enumerate(points):
            rows.append(_row(f"{paper}-{batch}-{index:02}", "待查", paper, batch,
                             density, ink))
    return rows


def _batch_map(result):
    return {(b["paper"], b["batch"]): b for b in result["drift_batches"]}


def test_small_reference_book_lowest_grade_goes_to_recheck():
    # 30 张基准、1% 尾部：最低档（低于全部基准的极端片）必须复测，且不再误入常规抽检
    rows = _dataset(ref_n=30, pending=[(0.20, 1500), (1.30, 700), (1.32, 720),
                                       (1.34, 740), (1.36, 760), (1.38, 780)])
    result = analyze(rows, 0.01)
    by_id = {row["sample_id"]: row for row in result["rows"]}
    lowest = next(row for row in result["rows"] if row["sample_id"].endswith("-P1-00"))
    assert lowest["density_percentile"] == 0.0
    assert lowest["tail_flagged"] is True
    assert lowest["decision"] == "复测墨层"
    assert lowest["tail_fraction_effective"] == pytest.approx(1 / 60, abs=1e-6)
    # 普通中段片仍是常规抽检
    ordinary = by_id["厚竹纸-P1-01"]
    assert ordinary["decision"] == "常规抽检"
    assert ordinary["tail_flagged"] is False


def test_recheck_list_never_covers_whole_batch():
    # 6 张待查全部极端：复测上限 = 5，至少 1 张留在常规抽检
    extreme = [(0.20, 100), (0.22, 110), (0.24, 120), (0.26, 130), (0.28, 140), (0.30, 150)]
    rows = _dataset(ref_n=30, pending=extreme)
    result = analyze(rows, 0.05)
    rechecks = [row for row in result["rows"] if row["decision"] == "复测墨层"]
    assert len(rechecks) == 5
    assert len(result["rows"]) == 6
    flagged = [row for row in result["rows"] if row["tail_flagged"]]
    assert len(flagged) == 6  # 6 张都触线，但 1 张被上限截下
    capped_row = next(row for row in result["rows"] if row["tail_flagged"] and row["decision"] != "复测墨层")
    assert capped_row["decision"] == "常规抽检"


def test_six_tied_at_same_scale_still_gets_conclusion():
    # 6 张完全同刻度（两指标都并列），极端度相同，按样本编号稳定截断
    tied = [(0.5, 300)] * 6
    rows = _dataset(ref_n=30, pending=tied)
    result_a = analyze(rows, 0.05)
    result_b = analyze(rows, 0.05)
    ids_a = [row["sample_id"] for row in result_a["rows"] if row["decision"] == "复测墨层"]
    ids_b = [row["sample_id"] for row in result_b["rows"] if row["decision"] == "复测墨层"]
    assert ids_a == ids_b  # 结果确定、可复现
    assert len(ids_a) == 5  # 上限 5，不铺满
    batch = result_a["drift_batches"][0]
    assert batch["action"] in {ACTION_RECHECK, ACTION_ISOLATE}
    assert batch["pending_count"] == 6
    checklist = drift_checklist(result_a)[0]
    assert len(checklist["remeasure_sample_ids"]) == 5
    assert checklist["recheck_capped"] is True


def test_batch_three_state_conclusions():
    # 平静批：取值围绕留出中位数（留出 density 1.0..1.88 中位 1.44，ink 200..640 中位 420），
    # 不触尾部也不产生漂移 -> 准予开印；极端批全部低位 -> 隔离。
    calm = [(1.42, 420), (1.44, 430), (1.46, 440), (1.40, 410), (1.48, 450), (1.43, 425)]
    wild = [(0.20, 100), (0.22, 110), (0.24, 120), (0.26, 130), (0.28, 140), (0.30, 150)]
    rows = _dataset(ref_n=30, batches={"A": calm, "B": wild})
    result = analyze(rows, 0.05)
    batches = _batch_map(result)
    key_a = ("厚竹纸", "A")
    key_b = ("厚竹纸", "B")
    assert batches[key_a]["action"] == ACTION_APPROVE
    assert batches[key_b]["action"] == ACTION_ISOLATE
    # cap 保证 6 张批最多复测 5 张、不铺满；隔离由漂移越限触发
    assert batches[key_b]["drift_hit"] is True
    assert batches[key_b]["recheck_saturated"] is False
    assert len(drift_checklist(result)[1]["remeasure_sample_ids"]) <= 5
    # 只有一张触线时是「复测后开印」，且复测名单不铺满
    one = [(0.20, 100), (1.42, 420), (1.44, 430), (1.46, 440), (1.40, 410), (1.48, 450)]
    result2 = analyze(_dataset(ref_n=30, pending=one), 0.05)
    batch2 = result2["drift_batches"][0]
    assert batch2["action"] == ACTION_RECHECK
    checklist = drift_checklist(result2)[0]
    assert len(checklist["remeasure_sample_ids"]) == 1


def test_demo_scenario_remains_valid():
    # 演示数据在默认 10% 尾部下，SL-Z01 复测、SL-C01 常规抽检的既定结论不回归
    from src.business.demo import demo_rows

    result = analyze(demo_rows(), 0.1)
    by_id = {row["sample_id"]: row for row in result["rows"]}
    assert by_id["SL-Z01"]["density_percentile"] == 0.0
    assert by_id["SL-Z01"]["decision"] == "复测墨层"
    assert 35 <= by_id["SL-C01"]["density_percentile"] <= 70
    assert by_id["SL-C01"]["decision"] == "常规抽检"
    # 每个待查批都有明确三态结论和复测清单
    for batch in drift_checklist(result):
        assert batch["action"] in {ACTION_APPROVE, ACTION_RECHECK, ACTION_ISOLATE}
        assert isinstance(batch["remeasure_sample_ids"], list)
