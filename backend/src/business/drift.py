from statistics import median

from .proofs import INDICATORS

DRIFT_LIMIT = 0.2
# 批次结论：三态，对应开印准入、复测后开印、整批隔离。
ACTION_APPROVE = "准予开印"
ACTION_RECHECK = "复测后开印"
ACTION_ISOLATE = "批次隔离复测"
LABELS = {"density": "光密度", "ink_mass": "墨层增重"}


def ks_distance(left, right):
    """两样本经验分布的 KS 距离（最大垂直差），纯标准库实现。

    与 scipy.stats.ks_2samp 的 statistic 同口径：合并刻度上两条
    经验累积分布差值的最大绝对值。
    """
    if not left or not right:
        raise ValueError("KS 距离需要两侧各至少一个读数。")
    points = sorted(set(left) | set(right))
    ordered_left = sorted(left)
    ordered_right = sorted(right)
    size_left = len(ordered_left)
    size_right = len(ordered_right)
    span = 0.0
    index_left = 0
    index_right = 0
    for point in points:
        while index_left < size_left and ordered_left[index_left] <= point:
            index_left += 1
        while index_right < size_right and ordered_right[index_right] <= point:
            index_right += 1
        diff = abs(index_left / size_left - index_right / size_right)
        if diff > span:
            span = diff
    return span


def measure_drift(paper, batch, holdout, pending, recheck_sample_ids=None, capped=False):
    """计算单批相对独立留出片的两维漂移，并给出整批处置。

    漂移口径：两维分位中位数相对留出中位数的最大绝对变化（百分点），
    KS 距离仅作描述量。整批处置为三态：
    - 漂移达到 20pp，或复测名单已铺满整批（尾部信号无法在批内消化）：隔离；
    - 有单张复测或本批出现被上限截断的尾部样片：复测后开印；
    - 其余：准予开印。
    """
    recheck_sample_ids = recheck_sample_ids or []
    differences = {}
    distances = {}
    for indicator in INDICATORS:
        base = [row[indicator] for row in holdout]
        current = [row[indicator] for row in pending]
        differences[indicator] = median(current) - median(base)
        distances[indicator] = ks_distance(base, current)
    direction = max(differences, key=lambda key: abs(differences[key]))
    shift = differences[direction]
    drift_hit = abs(shift) >= DRIFT_LIMIT
    saturated = len(recheck_sample_ids) >= len(pending)
    if drift_hit or saturated:
        action = ACTION_ISOLATE
    elif recheck_sample_ids or capped:
        action = ACTION_RECHECK
    else:
        action = ACTION_APPROVE
    return {
        "paper": paper,
        "batch": batch,
        "pending_count": len(pending),
        "holdout_count": len(holdout),
        "median_shift_pp": {key: round(value * 100, 3) for key, value in differences.items()},
        "ks_distance": {key: round(value, 4) for key, value in distances.items()},
        "direction": LABELS[direction] + ("向高位" if shift > 0 else "向低位" if shift < 0 else "无偏移"),
        "action": action,
        "drift_hit": drift_hit,
        "recheck_saturated": saturated,
        "priority_pp": round(abs(shift) * 100, 3),
    }
