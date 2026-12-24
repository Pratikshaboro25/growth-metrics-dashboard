"""Write tests/fixtures/planner_cases.json: reference answers from growthlens/stats.py for the JS calculator tests.

Run:  python scripts/make_planner_fixture.py
"""

import itertools
import json
from pathlib import Path

from scipy.stats import norm

from growthlens import stats

OUT = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "planner_cases.json"


def cases() -> dict:
    grid = []
    for baseline, mde, alpha, power in itertools.product(
            (0.02, 0.1, 0.35, 0.45, 0.8), (0.005, 0.01, 0.03, 0.05, 0.1), (0.01, 0.05, 0.1), (0.8, 0.9)):
        if baseline + mde >= 1:
            continue
        grid.append({"baseline": baseline, "mde": mde, "alpha": alpha, "power": power,
                     "n": stats.sample_size_per_group(baseline, mde, alpha, power)})
    durations = [{"n": n, "daily": d, "allocation": a, "days": stats.duration_days(n, d, a)}
                 for n, d, a in ((1471, 32.3, 1.0), (1471, 32.3, 0.5), (500, 1000, 0.1), (12000, 750, 0.8))]
    quantiles = [{"p": p, "z": float(norm.ppf(p))} for p in (0.001, 0.01, 0.025, 0.2, 0.5, 0.8, 0.95, 0.975, 0.995, 0.999)]
    invalid = [
        {"baseline": 0, "mde": 0.05, "alpha": 0.05, "power": 0.8},
        {"baseline": 0.5, "mde": 0, "alpha": 0.05, "power": 0.8},
        {"baseline": 0.97, "mde": 0.05, "alpha": 0.05, "power": 0.8},
        {"baseline": 0.3, "mde": 0.05, "alpha": 0.6, "power": 0.8},
        {"baseline": 0.3, "mde": 0.05, "alpha": 0.05, "power": 1.0},
        {"baseline": 0.3, "mde": -0.02, "alpha": 0.05, "power": 0.8},
    ]
    return {"sample_size": grid, "duration": durations, "quantiles": quantiles, "invalid": invalid}


if __name__ == "__main__":
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(cases(), indent=1), encoding="utf-8")
    print(f"wrote {OUT}")
