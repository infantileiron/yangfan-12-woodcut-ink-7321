"""自研 KS 距离与 scipy 对拍，并覆盖边界。"""
import pytest

from src.business.drift import ks_distance

try:
    from scipy.stats import ks_2samp
except Exception:  # pragma: no cover - 环境无 scipy 时退化为固定期望值
    ks_2samp = None


def test_ks_identical_samples_is_zero():
    values = [1.0, 2.0, 2.5, 3.0, 4.0]
    assert ks_distance(values, values) == 0.0


def test_ks_disjoint_samples_is_one():
    assert ks_distance([1.0, 2.0], [9.0, 10.0]) == 1.0


def test_ks_known_value():
    left = [1.0, 2.0, 3.0, 4.0]
    right = [2.0, 3.0, 4.0, 5.0, 6.0]
    # 手工刻度上的最大累积差：在 x=2 处 |1/4 - 1/5| = 0.05；x=5、6 处 |1 - 3/5| = 0.4
    assert ks_distance(left, right) == pytest.approx(0.4, abs=1e-12)


def test_ks_empty_rejected():
    with pytest.raises(ValueError):
        ks_distance([], [1.0])


@pytest.mark.skipif(ks_2samp is None, reason="环境未安装 scipy")
def test_ks_matches_scipy_across_cases():
    from random import Random

    rng = Random(20261208)
    for _ in range(40):
        left = [rng.gauss(0, 1) for _ in range(rng.randint(5, 80))]
        right = [rng.gauss(0.2, 1.2) for _ in range(rng.randint(5, 80))]
        expected = ks_2samp(left, right, method="asymp").statistic
        assert ks_distance(left, right) == pytest.approx(float(expected), abs=1e-12)
