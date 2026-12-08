from .drift import (
    ACTION_APPROVE,
    ACTION_ISOLATE,
    ACTION_RECHECK,
    DRIFT_LIMIT,
    measure_drift,
)
from .handoff import proof_result
from .percentiles import EmpiricalRanks
from .proofs import group_proofs


def _apply_recheck_cap(batch_rows):
    """把单批复测名单限制在「批内张数 - 1」，保证不铺满整批。

    尾部样片按极端度从高到低入选；同刻度样片极端度相同，按样本编号
    稳定截断，因此 6 张挤在同一刻度时也能给出确定结论。被截下的
    样片回到常规抽检，并由批次层升级处置（复测后开印或隔离）。
    """
    flagged = [row for row in batch_rows if row["tail_flagged"]]
    capacity = len(batch_rows) - 1
    capped = len(flagged) > capacity
    if capped:
        flagged.sort(key=lambda row: (-row["extremeness"], row["sample_id"]))
        selected = {row["sample_id"] for row in flagged[:capacity]}
        for row in batch_rows:
            if row["tail_flagged"] and row["sample_id"] not in selected:
                row["decision"] = "常规抽检"
    recheck_ids = [row["sample_id"] for row in batch_rows if row["decision"] == "复测墨层"]
    return recheck_ids, capped


def analyze(rows, parameter):
    drift = []
    samples = []
    effective_tails = set()
    for paper, reference, holdout, batches in group_proofs(rows):
        transformer = EmpiricalRanks(reference)
        holdout_ranks = transformer.transform(holdout)
        reference_size = transformer.reference_size
        for batch, pending in sorted(batches.items()):
            pending_ranks = transformer.transform(pending)
            batch_rows = [
                proof_result(row, rank, parameter, reference_size)
                for row, rank in zip(pending, pending_ranks)
            ]
            effective_tails.update(row["tail_fraction_effective"] for row in batch_rows)
            recheck_ids, capped = _apply_recheck_cap(batch_rows)
            drift.append(
                measure_drift(
                    paper, batch, holdout_ranks, pending_ranks,
                    recheck_sample_ids=recheck_ids, capped=capped,
                )
            )
            samples.extend(batch_rows)
    samples.sort(key=lambda row: (-row["extremeness"], row["sample_id"]))
    drift.sort(key=lambda item: (-item["priority_pp"], item["paper"], item["batch"]))
    rechecks = sum(row["decision"] == "复测墨层" for row in samples)
    counts = {ACTION_APPROVE: 0, ACTION_RECHECK: 0, ACTION_ISOLATE: 0}
    for batch in drift:
        counts[batch["action"]] += 1
    effective = min(effective_tails) if effective_tails else parameter
    return {
        "summary": (
            f"{len(samples)} 张待查试印片，{rechecks} 张须复测；"
            f"{counts[ACTION_APPROVE]} 批准予开印，{counts[ACTION_RECHECK]} 批复测后开印，"
            f"{counts[ACTION_ISOLATE]} 批隔离。"
        ),
        "rows": samples,
        "drift_batches": drift,
        "metrics": [
            {"label": "待查试印批", "value": len(drift)},
            {"label": "准予开印批", "value": counts[ACTION_APPROVE]},
            {"label": "复测后开印批", "value": counts[ACTION_RECHECK]},
            {"label": "批次隔离", "value": counts[ACTION_ISOLATE]},
            {"label": "漂移阈值（百分点）", "value": DRIFT_LIMIT * 100},
            {"label": "有效单侧尾部比例", "value": round(effective, 6)},
        ],
        "notes": [
            "分位以每种纸张各自的基准墨层为参照。反射光密度和墨层增重分别变换。",
            "尾部比例细过基准并列秩粒度时，按 1/(2×基准张数) 抬升有效阈值，保证最低档样片进入复测。",
            "单批复测名单至多为批内张数减一，不铺满整批；同刻度并列按样本编号稳定截断，整批仍给出处置结论。",
            "KS 距离用于查看两批总体形状差异。隔离批与复测批由领印员现场复测后再开印。",
        ],
    }
