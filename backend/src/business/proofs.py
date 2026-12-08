from collections import defaultdict

INDICATORS = ("density", "ink_mass")


def group_proofs(rows):
    sets = defaultdict(lambda: defaultdict(list))
    batch_splits = {}
    for row in rows:
        split = row["split"]
        key = (row["paper"], row["batch"])
        if batch_splits.setdefault(key, split) != split:
            raise ValueError(f"{row['batch']} 在同一纸面中重用了基准、留出或待查批号。")
        sets[row["paper"]][split].append(row)

    papers = {paper: groups for paper, groups in sets.items() if groups["待查"]}
    if not papers:
        raise ValueError("至少需要一个待查试印批。")
    for paper, groups in sorted(papers.items()):
        if len(groups["基准"]) < 30 or len(groups["留出"]) < 12:
            raise ValueError(f"{paper}至少需要 30 张基准片与 12 张独立留出片。")
        for indicator in INDICATORS:
            if len({row[indicator] for row in groups["基准"]}) < 4:
                raise ValueError(f"{paper}的基准指标 {indicator} 至少应有四个不同读数。")
        batches = defaultdict(list)
        for row in groups["待查"]:
            batches[row["batch"]].append(row)
        if any(len(batch) < 6 for batch in batches.values()):
            raise ValueError(f"{paper}的每个待查批至少需要 6 张试印片。")
        yield paper, groups["基准"], groups["留出"], batches
