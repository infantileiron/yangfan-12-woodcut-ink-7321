from bisect import bisect_left, bisect_right

from .proofs import INDICATORS


class EmpiricalRanks:
    """纸面内经验分位（并列秩）。

    映射口径：（小于读数的数量 + 0.5 × 等于读数的数量）/ 基准样本量，
    结果落在 [0, 1]；低于全部基准取 0，高于全部基准取 1。
    """

    def __init__(self, reference):
        self.references = {
            indicator: sorted(row[indicator] for row in reference)
            for indicator in INDICATORS
        }

    @property
    def reference_size(self):
        # 两个指标共用同一批基准片，取任一指标的样本量即可。
        return len(self.references[INDICATORS[0]])

    def transform(self, rows):
        return [{name: self.rank(name, row[name]) for name in self.references} for row in rows]

    def rank(self, name, reading):
        reference = self.references[name]
        left = bisect_left(reference, reading)
        right = bisect_right(reference, reading)
        return (left + right) / (2 * len(reference))
