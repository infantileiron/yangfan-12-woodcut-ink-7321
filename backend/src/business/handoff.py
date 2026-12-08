from .proofs import INDICATORS


def effective_tail(tail, reference_size):
    """返回可执行的单侧尾部比例。

    经验并列秩的最小非零分位是 1/(2N)（仅 1 张基准取该读数时）。
    用户给出的尾部比例若细过这个粒度，最低档样片在旧口径下会被
    误判进常规抽检，因此把有效阈值抬到 max(tail, 1/(2N))，
    保证任一侧极端至少能覆盖最低档样片。
    """
    floor = 1 / (2 * reference_size)
    return max(tail, floor)


def proof_result(row, ranks, tail, reference_size):
    """单张待查片处置。

    tail_flagged 表示是否真的落入尾部（按有效阈值）；
    最终 decision 还会在批次层受复测上限约束，见 algorithm.py。
    """
    threshold = effective_tail(tail, reference_size)
    tail_flagged = any(value <= threshold or value >= 1 - threshold for value in ranks.values())
    return {
        "sample_id": row["sample_id"],
        "batch": row["batch"],
        "paper": row["paper"],
        "density_percentile": round(ranks["density"] * 100, 3),
        "ink_mass_percentile": round(ranks["ink_mass"] * 100, 3),
        "extremeness": round(max(abs(value - 0.5) for value in ranks.values()) * 100, 3),
        "tail_fraction_effective": round(threshold, 6),
        "tail_flagged": tail_flagged,
        "decision": "复测墨层" if tail_flagged else "常规抽检",
    }


def drift_checklist(result):
    """每个待查批的复测清单与开印/复测/隔离结论。"""
    actions = {}
    for row in result["rows"]:
        if row["decision"] == "复测墨层":
            actions.setdefault((row["paper"], row["batch"]), []).append(row["sample_id"])
    capped = {
        (row["paper"], row["batch"])
        for row in result["rows"]
        if row.get("tail_flagged") and row["decision"] != "复测墨层"
    }
    return [
        {
            **batch,
            "remeasure_sample_ids": actions.get((batch["paper"], batch["batch"]), []),
            "recheck_capped": (batch["paper"], batch["batch"]) in capped,
        }
        for batch in result["drift_batches"]
    ]
