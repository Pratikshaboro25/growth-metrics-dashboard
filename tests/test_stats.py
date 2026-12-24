"""Experiment statistics checked against statsmodels / scipy, plus invalid-input handling."""

import json
import math
from pathlib import Path

import numpy as np
import pytest
from scipy.optimize import brentq
from scipy.stats import chi2
from statsmodels.stats.proportion import confint_proportions_2indep, power_proportions_2indep, proportions_ztest

from growthlens import stats


@pytest.mark.parametrize("xc,nc,xt,nt", [(625, 1479, 705, 1462), (50, 1000, 70, 1000), (9, 40, 15, 41), (0, 100, 3, 100)])
def test_z_test_matches_statsmodels(xc, nc, xt, nt):
    r = stats.two_proportion_test(xc, nc, xt, nt)
    z, p = proportions_ztest([xt, xc], [nt, nc])  # pooled variance under H0
    assert r.z == pytest.approx(z, rel=1e-10)
    assert r.p_value == pytest.approx(p, rel=1e-9)
    lo, hi = confint_proportions_2indep(xt, nt, xc, nc, method="wald", compare="diff")
    assert (r.ci_low, r.ci_high) == pytest.approx((lo, hi), rel=1e-10)
    assert r.diff == pytest.approx(xt / nt - xc / nc)
    assert r.rel_lift == pytest.approx((xt / nt) / (xc / nc) - 1) if xc else math.isnan(r.rel_lift)


def test_identical_zero_rates_give_p_one():
    r = stats.two_proportion_test(0, 100, 0, 100)
    assert r.p_value == 1.0 and r.z == 0.0


@pytest.mark.parametrize("bad", [(-1, 10, 1, 10), (11, 10, 1, 10), (1, 0, 1, 10), (1.5, 10, 1, 10)])
def test_invalid_counts_rejected(bad):
    with pytest.raises(ValueError):
        stats.two_proportion_test(*bad)


def test_srm_check():
    ok = stats.srm_check(1479, 1462)
    stat = (1479 - 1470.5) ** 2 / 1470.5 + (1462 - 1470.5) ** 2 / 1470.5
    assert ok["chi2"] == pytest.approx(stat)
    assert ok["p_value"] == pytest.approx(chi2.sf(stat, 1))
    assert not ok["srm_detected"]
    assert stats.srm_check(1000, 1200)["srm_detected"]          # p ~ 1e-5: clear mismatch
    assert not stats.srm_check(1000, 1150)["srm_detected"]      # p ~ 0.0012: just above the 0.001 threshold
    with pytest.raises(ValueError):
        stats.srm_check(0, 0)


@pytest.mark.parametrize("p1,mde,alpha,power", [(0.35, 0.05, 0.05, 0.8), (0.1, 0.01, 0.05, 0.9), (0.45, 0.03, 0.01, 0.8),
                                                (0.02, 0.005, 0.1, 0.8), (0.8, 0.1, 0.05, 0.9)])
def test_sample_size_agrees_with_statsmodels_power(p1, mde, alpha, power):
    n = stats.sample_size_per_group(p1, mde, alpha, power)

    def sm_power(k):
        # statsmodels: diff = prop1 - prop2, so prop2 is the baseline and prop1 = baseline + MDE
        return power_proportions_2indep(mde, p1, k, alpha=alpha, return_results=False)

    # statsmodels' power at our n reaches the target; the continuous solution is within one user of ours.
    assert sm_power(n) >= power - 1e-9
    n_star = brentq(lambda k: sm_power(k) - power, 2, 10 * n)
    assert abs(math.ceil(n_star) - n) <= 1


def test_sample_size_shrinks_with_larger_mde():
    ns = [stats.sample_size_per_group(0.3, m) for m in (0.01, 0.02, 0.05, 0.1)]
    assert ns == sorted(ns, reverse=True)


@pytest.mark.parametrize("args", [(0, 0.05), (1, 0.05), (0.5, 0), (0.97, 0.05), (0.3, -0.01)])
def test_sample_size_invalid(args):
    with pytest.raises(ValueError):
        stats.sample_size_per_group(*args)


@pytest.mark.parametrize("kw", [{"alpha": 0.6}, {"alpha": 0}, {"power": 0.4}, {"power": 1.0}])
def test_sample_size_invalid_alpha_power(kw):
    with pytest.raises(ValueError):
        stats.sample_size_per_group(0.3, 0.05, **kw)


def test_duration():
    assert stats.duration_days(1471, 32.3) == math.ceil(2942 / 32.3)
    assert stats.duration_days(1471, 32.3, 0.5) == math.ceil(2942 / 16.15)
    for bad in [(0, 10, 1), (10, 0, 1), (10, 10, 0), (10, 10, 1.2)]:
        with pytest.raises(ValueError):
            stats.duration_days(*bad)


def test_power_matches_statsmodels():
    for n in (500, 1471, 4000):
        ours = stats.power_two_proportions(0.35, 0.05, n)
        sm = power_proportions_2indep(0.05, 0.35, n, return_results=False)
        assert ours == pytest.approx(sm, abs=2e-4)   # statsmodels adds the negligible opposite tail


def _r(diff, lo, hi, p):
    return stats.TwoPropResult(1000, 300, 1000, 300 + int(diff * 1000), 0.3, 0.3 + diff, diff, diff / 0.3, 0.0, p, lo, hi, 0.05)


def test_decision_rule():
    srm_ok = {"srm_detected": False}
    good_g = {"d7": _r(0.0, -0.01, 0.01, 0.9)}
    assert stats.decide(_r(0.03, 0.01, 0.05, 0.001), good_g, srm_ok)["decision"] == "SHIP"
    assert stats.decide(_r(0.01, -0.01, 0.03, 0.3), good_g, srm_ok)["decision"] == "ITERATE"
    assert stats.decide(_r(-0.03, -0.05, -0.01, 0.001), good_g, srm_ok)["decision"] == "REJECT"
    bad_g = {"d7": _r(-0.02, -0.035, -0.005, 0.01)}
    assert stats.decide(_r(0.03, 0.01, 0.05, 0.001), bad_g, srm_ok)["decision"] == "REJECT"
    assert stats.decide(_r(0.03, 0.01, 0.05, 0.001), good_g, {"srm_detected": True})["decision"] == "INVALID"


def test_planner_fixture_is_current():
    """The JS tests compare against this file; it must equal what the Python implementation produces now."""
    import importlib.util
    path = Path(__file__).resolve().parents[1] / "scripts" / "make_planner_fixture.py"
    spec = importlib.util.spec_from_file_location("mk", path)
    mk = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mk)
    committed = json.loads((Path(__file__).parent / "fixtures" / "planner_cases.json").read_text())
    assert committed == json.loads(json.dumps(mk.cases()))


def test_ci_coverage_by_simulation():
    """Sanity check: the 95% Wald CI covers the true difference about 95% of the time at our sample sizes."""
    rng = np.random.default_rng(0)
    pc, pt, n, hits, reps = 0.43, 0.48, 1470, 0, 2000
    for _ in range(reps):
        r = stats.two_proportion_test(int(rng.binomial(n, pc)), n, int(rng.binomial(n, pt)), n)
        hits += r.ci_low <= pt - pc <= r.ci_high
    assert 0.93 <= hits / reps <= 0.97
