from statistics import median

from scipy.stats import ks_2samp

from .proofs import INDICATORS

DRIFT_LIMIT = 0.2
LABELS = {"density": "光密度", "ink_mass": "墨层增重"}


def measure_drift(paper, batch, holdout, pending):
    differences = {}
    distances = {}
    for indicator in INDICATORS:
        base = [row[indicator] for row in holdout]
        current = [row[indicator] for row in pending]
        differences[indicator] = median(current) - median(base)
        distances[indicator] = float(ks_2samp(base, current, method="asymp").statistic)
    direction = max(differences, key=lambda key: abs(differences[key]))
    shift = differences[direction]
    needs_recheck = abs(shift) >= DRIFT_LIMIT
    return {
        "paper": paper,
        "batch": batch,
        "pending_count": len(pending),
        "holdout_count": len(holdout),
        "median_shift_pp": {key: round(value * 100, 3) for key, value in differences.items()},
        "ks_distance": {key: round(value, 4) for key, value in distances.items()},
        "direction": LABELS[direction] + ("向高位" if shift > 0 else "向低位" if shift < 0 else "无偏移"),
        "action": "批次隔离复测" if needs_recheck else "维持试印",
        "priority_pp": round(abs(shift) * 100, 3),
    }
