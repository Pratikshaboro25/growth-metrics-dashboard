/* Experiment-planning statistics for the dashboard (same formulas as growthlens/stats.py).
 * Sample size per group, two-sided test of two proportions, normal approximation:
 *   n = [ z(1-a/2) * sqrt(2 pbar (1-pbar)) + z(power) * sqrt(p1(1-p1) + p2(1-p2)) ]^2 / (p2-p1)^2,  p2 = p1 + MDE
 * Verified against the Python implementation (tests/js) and statsmodels (tests/test_stats.py). */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) module.exports = factory();
  else root.GLStats = factory();
})(typeof self !== 'undefined' ? self : this, function () {
  'use strict';

  // Inverse standard normal CDF: Acklam's rational approximation (relative error < 1.2e-9).
  function normInv(p) {
    if (!(p > 0 && p < 1)) throw new RangeError('p must be strictly between 0 and 1');
    const a = [-3.969683028665376e+01, 2.209460984245205e+02, -2.759285104469687e+02, 1.383577518672690e+02, -3.066479806614716e+01, 2.506628277459239e+00];
    const b = [-5.447609879822406e+01, 1.615858368580409e+02, -1.556989798598866e+02, 6.680131188771972e+01, -1.328068155288572e+01];
    const c = [-7.784894002430293e-03, -3.223964580411365e-01, -2.400758277161838e+00, -2.549732539343734e+00, 4.374664141464968e+00, 2.938163982698783e+00];
    const d = [7.784695709041462e-03, 3.224671290700398e-01, 2.445134137142996e+00, 3.754408661907416e+00];
    const lo = 0.02425, hi = 1 - lo;
    let q, r;
    if (p < lo) {
      q = Math.sqrt(-2 * Math.log(p));
      return (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1);
    }
    if (p > hi) {
      q = Math.sqrt(-2 * Math.log(1 - p));
      return -(((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1);
    }
    q = p - 0.5; r = q * q;
    return (((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r + a[4]) * r + a[5]) * q / (((((b[0] * r + b[1]) * r + b[2]) * r + b[3]) * r + b[4]) * r + 1);
  }

  // Standard normal CDF via erf (Abramowitz & Stegun 7.1.26, |error| < 1.5e-7); used for display of power only.
  function normCdf(x) {
    const t = 1 / (1 + 0.3275911 * Math.abs(x) / Math.SQRT2);
    const y = 1 - (((((1.061405429 * t - 1.453152027) * t) + 1.421413741) * t - 0.284496736) * t + 0.254829592) * t * Math.exp(-x * x / 2);
    return x >= 0 ? (1 + y) / 2 : (1 - y) / 2;
  }

  function isNum(v) { return typeof v === 'number' && Number.isFinite(v); }

  function validate(baseline, mde, alpha, power) {
    if (![baseline, mde, alpha, power].every(isNum)) throw new TypeError('All inputs must be numbers');
    if (!(baseline > 0 && baseline < 1)) throw new RangeError('Baseline must be between 0% and 100% (exclusive)');
    if (!(mde > 0)) throw new RangeError('MDE must be greater than 0');
    if (!(baseline + mde < 1)) throw new RangeError('Baseline + MDE must be below 100%');
    if (!(alpha > 0 && alpha < 0.5)) throw new RangeError('Significance level must be between 0 and 0.5');
    if (!(power >= 0.5 && power < 1)) throw new RangeError('Power must be at least 50% and below 100%');
  }

  function sampleSizePerGroup(baseline, mde, alpha, power) {
    validate(baseline, mde, alpha, power);
    const p2 = baseline + mde, pbar = (baseline + p2) / 2;
    const za = normInv(1 - alpha / 2), zb = normInv(power);
    const num = Math.pow(za * Math.sqrt(2 * pbar * (1 - pbar)) + zb * Math.sqrt(baseline * (1 - baseline) + p2 * (1 - p2)), 2);
    return Math.ceil(num / (mde * mde) - 1e-9);
  }

  function durationDays(nPerGroup, dailyEligible, allocation) {
    if (![nPerGroup, dailyEligible, allocation].every(isNum)) throw new TypeError('All inputs must be numbers');
    if (!(nPerGroup > 0)) throw new RangeError('Sample size must be positive');
    if (!(dailyEligible > 0)) throw new RangeError('Daily eligible users must be greater than 0');
    if (!(allocation > 0 && allocation <= 1)) throw new RangeError('Traffic allocation must be between 0% and 100%');
    return Math.ceil(2 * nPerGroup / (dailyEligible * allocation) - 1e-9);
  }

  function power(baseline, mde, nPerGroup, alpha) {
    const p2 = baseline + mde, pbar = (baseline + p2) / 2, za = normInv(1 - alpha / 2);
    const se0 = Math.sqrt(2 * pbar * (1 - pbar) / nPerGroup);
    const se1 = Math.sqrt((baseline * (1 - baseline) + p2 * (1 - p2)) / nPerGroup);
    return normCdf((Math.abs(mde) - za * se0) / se1);
  }

  return { normInv, normCdf, sampleSizePerGroup, durationDays, power };
});
