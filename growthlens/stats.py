"""Frequentist A/B testing statistics used by the pipeline (and mirrored in dashboard/stats.js).

Methods (all standard, normal-approximation):
  * SRM check: chi-square goodness-of-fit of assignment counts against the planned split.
  * Two-proportion z-test with POOLED standard error (H0: p_t = p_c), two-sided p-value.
  * 95% CI for the difference (treatment - control) with the UNPOOLED (Wald) standard error.
  * Sample size per group for a two-sided test of two proportions:
        n = [ z_(1-a/2) * sqrt(2 * pbar * (1 - pbar)) + z_(1-b) * sqrt(p1(1-p1) + p2(1-p2)) ]^2 / (p2 - p1)^2
    with p2 = p1 + MDE and pbar = (p1 + p2) / 2, rounded up.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass

from scipy.stats import chisquare, norm


@dataclass(frozen=True)
class TwoPropResult:
    n_c: int
    x_c: int
    n_t: int
    x_t: int
    rate_c: float
    rate_t: float
    diff: float           # absolute difference, treatment - control (proportion, not pp)
    rel_lift: float       # diff / rate_c
    z: float
    p_value: float
    ci_low: float
    ci_high: float
    alpha: float

    def as_dict(self) -> dict:
        return asdict(self)


def _check_counts(x: int, n: int, label: str) -> None:
    if not (isinstance(x, int | float) and isinstance(n, int | float)):
        raise TypeError(f"{label}: counts must be numbers")
    if n <= 0 or x < 0 or x > n or int(x) != x or int(n) != n:
        raise ValueError(f"{label}: need integers with 0 <= x <= n and n > 0 (got x={x}, n={n})")


def two_proportion_test(x_c: int, n_c: int, x_t: int, n_t: int, alpha: float = 0.05) -> TwoPropResult:
    _check_counts(x_c, n_c, "control")
    _check_counts(x_t, n_t, "treatment")
    if not 0 < alpha < 1:
        raise ValueError("alpha must be between 0 and 1")
    p_c, p_t = x_c / n_c, x_t / n_t
    diff = p_t - p_c
    pooled = (x_c + x_t) / (n_c + n_t)
    se_pooled = math.sqrt(pooled * (1 - pooled) * (1 / n_c + 1 / n_t))
    if se_pooled == 0:
        z, p = 0.0, 1.0
    else:
        z = diff / se_pooled
        p = 2 * norm.sf(abs(z))
    se = math.sqrt(p_c * (1 - p_c) / n_c + p_t * (1 - p_t) / n_t)
    zc = norm.ppf(1 - alpha / 2)
    return TwoPropResult(
        n_c=int(n_c), x_c=int(x_c), n_t=int(n_t), x_t=int(x_t), rate_c=p_c, rate_t=p_t,
        diff=diff, rel_lift=diff / p_c if p_c > 0 else float("nan"), z=z, p_value=float(p),
        ci_low=diff - zc * se, ci_high=diff + zc * se, alpha=alpha,
    )


def srm_check(n_c: int, n_t: int, expected_share_t: float = 0.5, threshold: float = 0.001) -> dict:
    if n_c < 0 or n_t < 0 or n_c + n_t == 0:
        raise ValueError("assignment counts must be non-negative and not both zero")
    if not 0 < expected_share_t < 1:
        raise ValueError("expected_share_t must be between 0 and 1")
    total = n_c + n_t
    stat, p = chisquare([n_c, n_t], f_exp=[total * (1 - expected_share_t), total * expected_share_t])
    return {"n_control": int(n_c), "n_treatment": int(n_t), "share_treatment": n_t / total,
            "chi2": float(stat), "p_value": float(p), "threshold": threshold, "srm_detected": bool(p < threshold)}


def sample_size_per_group(baseline: float, mde_abs: float, alpha: float = 0.05, power: float = 0.8) -> int:
    """Users per group to detect an absolute lift `mde_abs` over `baseline` (two-sided test)."""
    if not 0 < baseline < 1:
        raise ValueError("baseline must be between 0 and 1 (exclusive)")
    if mde_abs <= 0:
        raise ValueError("MDE must be positive")
    p2 = baseline + mde_abs
    if p2 >= 1:
        raise ValueError("baseline + MDE must be below 1")
    if not 0 < alpha < 0.5:
        raise ValueError("alpha must be between 0 and 0.5")
    if not 0.5 <= power < 1:
        raise ValueError("power must be at least 0.5 and below 1")
    pbar = (baseline + p2) / 2
    za, zb = norm.ppf(1 - alpha / 2), norm.ppf(power)
    num = (za * math.sqrt(2 * pbar * (1 - pbar)) + zb * math.sqrt(baseline * (1 - baseline) + p2 * (1 - p2))) ** 2
    return math.ceil(num / mde_abs ** 2)


def duration_days(n_per_group: int, daily_eligible: float, allocation: float = 1.0) -> int:
    """Days to enrol 2 x n users when `allocation` (0-1] of daily eligible users enter the test."""
    if n_per_group <= 0:
        raise ValueError("n_per_group must be positive")
    if daily_eligible <= 0:
        raise ValueError("daily eligible users must be positive")
    if not 0 < allocation <= 1:
        raise ValueError("allocation must be in (0, 1]")
    return math.ceil(2 * n_per_group / (daily_eligible * allocation))


def decide(primary: TwoPropResult, guardrails: dict[str, TwoPropResult], srm: dict, alpha: float = 0.05) -> dict:
    """Apply the decision rule from the predefined experiment plan (config.EXPERIMENT_PLAN['decision_rule'])."""
    breached = [k for k, g in guardrails.items() if g.ci_high < 0]
    if srm["srm_detected"]:
        return {"decision": "INVALID", "reason": "Sample ratio mismatch: assignment is not trustworthy.", "guardrails_breached": breached}
    if (primary.p_value < alpha and primary.diff < 0) or breached:
        reason = ("A guardrail is significantly worse: " + ", ".join(breached)) if breached else "Primary metric significantly worse."
        return {"decision": "REJECT", "reason": reason, "guardrails_breached": breached}
    if primary.p_value < alpha and primary.diff > 0:
        return {"decision": "SHIP", "reason": "Primary metric improved significantly and no guardrail is significantly worse.",
                "guardrails_breached": breached}
    return {"decision": "ITERATE", "reason": "No statistically significant change in the primary metric.", "guardrails_breached": breached}


def power_two_proportions(baseline: float, mde_abs: float, n_per_group: int, alpha: float = 0.05) -> float:
    """Power of the two-sided test with n users per group (same normal approximation as the sample size)."""
    if n_per_group <= 0:
        raise ValueError("n_per_group must be positive")
    p2 = baseline + mde_abs
    if not (0 < baseline < 1 and 0 < p2 < 1):
        raise ValueError("baseline and baseline + MDE must be between 0 and 1")
    pbar = (baseline + p2) / 2
    za = norm.ppf(1 - alpha / 2)
    se0 = math.sqrt(2 * pbar * (1 - pbar) / n_per_group)
    se1 = math.sqrt((baseline * (1 - baseline) + p2 * (1 - p2)) / n_per_group)
    return float(norm.cdf((abs(mde_abs) - za * se0) / se1))
