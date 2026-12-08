from bisect import bisect_left, bisect_right

from .proofs import INDICATORS


class EmpiricalRanks:
    def __init__(self, reference):
        self.references = {
            indicator: sorted(row[indicator] for row in reference)
            for indicator in INDICATORS
        }

    def transform(self, rows):
        return [{name: self.rank(name, row[name]) for name in self.references} for row in rows]

    def rank(self, name, reading):
        reference = self.references[name]
        left = bisect_left(reference, reading)
        right = bisect_right(reference, reading)
        return (left + right) / (2 * len(reference))
