from random import Random


PAPERS = (("Z", "厚竹纸", 0.92, 370), ("C", "压光棉纸", 1.42, 680))


def sample(sample_id, split, paper, batch, density, ink_mass):
    return {
        "sample_id": sample_id,
        "split": split,
        "paper": paper,
        "batch": batch,
        "density": round(density, 2),
        "ink_mass": round(ink_mass),
    }


def demo_rows():
    rng = Random(52112)
    rows = []
    for prefix, paper, density, ink in PAPERS:
        for split, count, stage in (("基准", 72, "B"), ("留出", 24, "H")):
            for index in range(count):
                fluctuation = rng.gauss(0, 0.65)
                rows.append(sample(
                    f"SL-{prefix}{stage}{index+1:03}", split, paper, f"{prefix}-{stage}-25",
                    density + 0.11 * fluctuation, ink + 56 * fluctuation + rng.uniform(-11, 11),
                ))
        offsets = [-6, -1.9, -1.55, -1.4, -1.25, -1.1, -0.9, -0.55] if prefix == "Z" else [
            0, 0.16, 0.32, -0.48, -0.26, -0.15, 0.44, 1.7,
        ]
        for index, offset in enumerate(offsets, start=1):
            rows.append(sample(
                f"SL-{prefix}{index:02}", "待查", paper, f"{prefix}-TEST-1125",
                density + 0.11 * offset, ink + 52 * offset,
            ))
    return rows
