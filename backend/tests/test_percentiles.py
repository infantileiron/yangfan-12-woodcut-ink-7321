"""并列秩经验分位与有效尾部下限。"""
from src.business.handoff import effective_tail
from src.business.percentiles import EmpiricalRanks
from src.business.proofs import INDICATORS


def _reference(paper="厚竹纸", n=30, start=1.0):
    return [
        {"sample_id": f"B{i:03}", "split": "基准", "paper": paper, "batch": "B-1",
         "density": round(start + i * 0.05, 3), "ink_mass": 100 + i * 10}
        for i in range(n)
    ]


def test_midrank_formula_and_clamping():
    reference = _reference()
    ranks = EmpiricalRanks(reference)
    # 低于全部基准 -> 0；高于全部 -> 1
    assert ranks.rank("density", 0.01) == 0.0
    assert ranks.rank("density", 99.0) == 1.0
    # 最低档（与基准最小值并列）：left=0,right=1 -> 1/(2N)
    assert ranks.rank("density", reference[0]["density"]) == 1 / (2 * len(reference))
    assert ranks.reference_size == len(reference)


def test_ties_share_the_same_rank():
    reference = _reference()
    for row in reference[:6]:
        row["density"] = 1.0  # 6 张挤在同一刻度
    ranks = EmpiricalRanks(reference)
    tied = [ranks.rank("density", 1.0)]
    # 并列读数取同一秩：(0 + 6)/(2*30) = 0.1
    assert tied == [0.1]


def test_effective_tail_lifts_floor_for_small_reference_book():
    # 30 张基准、1% 尾部：粒度下限 1/60 ≈ 0.01667 高于用户阈值 0.01
    assert effective_tail(0.01, 30) == 1 / 60
    # 72 张基准、1% 尾部：粒度下限 1/144 ≈ 0.00694 低于 0.01，保持用户阈值
    assert effective_tail(0.01, 72) == 0.01
    # 默认 10% 不受影响
    assert effective_tail(0.1, 30) == 0.1


def test_lowest_reading_enters_recheck_at_one_percent():
    # 回归：30 张小基准册 + 1% 尾部时，最低档样片必须进复测而非常规抽检
    reference = _reference(n=30)
    ranks = EmpiricalRanks(reference)
    threshold = effective_tail(0.01, ranks.reference_size)
    lowest = ranks.rank("density", reference[0]["density"])
    assert lowest <= threshold
    middle = ranks.rank("density", reference[15]["density"])
    assert threshold < middle < 1 - threshold
