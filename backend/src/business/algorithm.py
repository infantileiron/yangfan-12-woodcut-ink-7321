from .drift import DRIFT_LIMIT, measure_drift
from .handoff import proof_result
from .percentiles import EmpiricalRanks
from .proofs import group_proofs


def analyze(rows, parameter):
    drift = []
    samples = []
    for paper, reference, holdout, batches in group_proofs(rows):
        transformer = EmpiricalRanks(reference)
        holdout_ranks = transformer.transform(holdout)
        for batch, pending in sorted(batches.items()):
            pending_ranks = transformer.transform(pending)
            drift.append(measure_drift(paper, batch, holdout_ranks, pending_ranks))
            samples.extend(proof_result(row, rank, parameter) for row, rank in zip(pending, pending_ranks))
    samples.sort(key=lambda row: (-row["extremeness"], row["sample_id"]))
    drift.sort(key=lambda item: (-item["priority_pp"], item["paper"], item["batch"]))
    rechecks = sum(row["decision"] == "复测墨层" for row in samples)
    isolated = sum(batch["action"] == "批次隔离复测" for batch in drift)
    return {
        "summary": f"{len(samples)} 张待查试印片，{rechecks} 张须复测，{isolated} 个同纸面批次须隔离。",
        "rows": samples,
        "drift_batches": drift,
        "metrics": [
            {"label": "待查试印批", "value": len(drift)},
            {"label": "批次隔离", "value": isolated},
            {"label": "漂移阈值（百分点）", "value": DRIFT_LIMIT * 100},
        ],
        "notes": [
            "分位以每种纸张各自的基准墨层为参照。反射光密度和墨层增重分别变换。",
            "KS 距离用于查看两批总体形状差异。班次首件复测仍由领印员签发。",
        ],
    }
