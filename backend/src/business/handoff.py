def proof_result(row, ranks, tail):
    extremes = any(value <= tail or value >= 1 - tail for value in ranks.values())
    return {
        "sample_id": row["sample_id"],
        "batch": row["batch"],
        "paper": row["paper"],
        "density_percentile": round(ranks["density"] * 100, 3),
        "ink_mass_percentile": round(ranks["ink_mass"] * 100, 3),
        "extremeness": round(max(abs(value - 0.5) for value in ranks.values()) * 100, 3),
        "decision": "复测墨层" if extremes else "常规抽检",
    }


def drift_checklist(result):
    actions = {}
    for row in result["rows"]:
        if row["decision"] == "复测墨层":
            actions.setdefault((row["paper"], row["batch"]), []).append(row["sample_id"])
    return [
        {**batch, "remeasure_sample_ids": actions.get((batch["paper"], batch["batch"]), [])}
        for batch in result["drift_batches"]
    ]
