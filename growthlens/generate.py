"""Generate the SIMULATED QuizLoop event log.

Nothing here is real user data. The generator follows plausible product patterns (channel quality, a
decaying engagement curve, weekends, a re-engagement campaign) so that the analytics can be built and
explained end to end. Events after the observation end are never written, exactly as in a real export.

Outputs
  data/users.csv              user_id, install_ts, channel
  data/events.csv.gz          event_id, user_id, event_ts, event_name, attempt_id, variant, score
  data/simulation_truth.json  the true simulated experiment effect (known only because the data is simulated)

Run:  python -m growthlens.generate
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta

import numpy as np
import pandas as pd

from . import config as C


def _channel_draw(rng: np.random.Generator, n: int) -> np.ndarray:
    names = list(C.CHANNELS)
    probs = np.array([C.CHANNELS[c]["share"] for c in names])
    return rng.choice(names, size=n, p=probs / probs.sum())


def _installs(rng: np.random.Generator) -> pd.DataFrame:
    rows = []
    for d in range(C.N_DAYS):
        day = C.START + timedelta(days=d)
        week = d // 7
        lam = (C.INSTALLS_WEEK0 + C.INSTALLS_WEEKLY_GROWTH * week) / 7 * C.WEEKDAY_FACTOR[day.weekday()]
        n = rng.poisson(lam)
        # Evening-heavy install times.
        hours = rng.choice(24, size=n, p=_hour_profile())
        secs = rng.integers(0, 3600, size=n)
        for h, s in zip(hours, secs, strict=True):
            rows.append(datetime.combine(day, datetime.min.time()) + timedelta(hours=int(h), seconds=int(s)))
    rows.sort()
    df = pd.DataFrame({"install_ts": rows})
    df["user_id"] = np.arange(1, len(df) + 1)
    df["channel"] = _channel_draw(rng, len(df))
    return df[["user_id", "install_ts", "channel"]]


def _hour_profile() -> np.ndarray:
    w = np.array([1, 0.5, 0.3, 0.2, 0.2, 0.4, 1, 2, 3, 3, 3, 3, 3, 3, 3, 3, 4, 5, 6, 7, 8, 8, 6, 3], dtype=float)
    return w / w.sum()


def simulate_user(u, treated: bool | None, seed: int, obs_end: pd.Timestamp) -> list[tuple]:
    """All events for one user. Each user has an independent random stream seeded by (seed, user_id), so the same
    user can be re-simulated under the other experiment arm with identical luck (used for the ground truth)."""
    rng = np.random.default_rng([seed, int(u.user_id)])
    eng = C.ENGAGEMENT
    exp = C.EXPERIMENT
    camp_lo, camp_hi = (pd.Timestamp(d) for d in eng["campaign_dates"])
    q = C.CHANNELS[u.channel]["quality"]
    out: list[tuple] = []

    def add(ts, name, attempt_key=None, variant=None, score=None):
        if ts <= obs_end:
            out.append((u.user_id, ts, name, attempt_key, variant, score))

    n_attempt = 0

    def quiz(ts, complete_p):
        nonlocal n_attempt
        n_attempt += 1
        key = n_attempt
        add(ts, "quiz_start", key)
        if rng.random() < complete_p:
            done = ts + pd.Timedelta(minutes=float(rng.uniform(5, 16)))
            add(done, "quiz_complete", key, score=int(np.clip(rng.normal(62, 15), 5, 100)))
            return done
        return None

    add(u.install_ts, "app_install")
    if rng.random() >= min(0.95, C.P_SIGNUP * q ** 0.5):
        return out
    if rng.random() < 0.08:
        signup = u.install_ts + pd.Timedelta(days=int(rng.integers(1, 4)), minutes=float(rng.uniform(0, 600)))
    else:
        signup = u.install_ts + pd.Timedelta(minutes=float(rng.lognormal(np.log(4), 1.0)))
    if signup > obs_end:
        return out
    add(signup, "signup")
    if treated is not None:
        add(signup, "experiment_assigned", variant="treatment" if treated else "control")
    treated = bool(treated)

    onboarded = rng.random() < C.P_ONBOARD
    onboard_ts = signup + pd.Timedelta(minutes=float(rng.uniform(1, 6)))
    if onboarded:
        add(onboard_ts, "onboarding_complete")

    u_start, u_complete, late = rng.random(), rng.random(), rng.random() < 0.05
    if rng.random() < 0.55:
        delay = pd.Timedelta(minutes=float(rng.uniform(1, 50)))
    else:
        delay = pd.Timedelta(hours=float(min(rng.exponential(30), 160)))
    heterogeneity = rng.gamma(2.0, 0.5)
    base_start = C.P_FIRST_START_7D * q * (1.0 if onboarded else 0.25)
    p_start = min(0.95, base_start * (exp["treatment_start_mult"] if treated else 1.0))
    p_comp = C.P_FIRST_COMPLETE + (exp["treatment_complete_add"] if treated else 0.0)
    first_start_ts = (onboard_ts if onboarded else signup) + delay

    started = u_start < p_start
    if not started and late:
        first_start_ts = signup + pd.Timedelta(days=float(rng.uniform(8, 20)))
        started = True
    if not started:
        days = pd.date_range(signup.normalize() + pd.Timedelta(days=1), obs_end.normalize(), freq="D")
        for day in days[rng.random(len(days)) < eng["dormant_return"] * q]:
            quiz(day + pd.Timedelta(hours=float(rng.uniform(8, 23))), 0.6)
        return out

    done = quiz(first_start_ts, 1.0 if u_complete < p_comp else 0.0)
    peak = (eng["activated_peak"] if done is not None else eng["engaged_peak"]) * q * heterogeneity
    first_day = first_start_ts.normalize()
    days = pd.date_range(first_day + pd.Timedelta(days=1), obs_end.normalize(), freq="D")
    if len(days) == 0:
        return out
    t = (days - first_day).days.to_numpy()
    p = eng["floor"] * q * heterogeneity + peak * np.exp(-t / eng["decay_days"])
    p *= np.where(days.day_of_week >= 5, 1.15, 1.0)
    p *= np.where((days >= camp_lo) & (days <= camp_hi), eng["campaign_mult"], 1.0)
    for day in days[rng.random(len(days)) < np.clip(p, 0, 0.95)]:
        for _ in range(1 + rng.poisson(0.45 * heterogeneity)):
            ts = day + pd.Timedelta(hours=float(rng.choice(24, p=_hour_profile())), minutes=float(rng.uniform(0, 59)))
            add(ts, "app_open")
            quiz(ts + pd.Timedelta(seconds=float(rng.uniform(5, 90))), 0.80)
    return out


def _activated_7d(events: list[tuple]) -> bool:
    signup = next((e[1] for e in events if e[2] == "signup"), None)
    if signup is None:
        return False
    end = signup + pd.Timedelta(hours=C.ACTIVATION_WINDOW_H)
    return any(e[2] == "quiz_complete" and signup <= e[1] <= end for e in events)


def main(seed: int = C.SEED, out_dir=None) -> dict:
    out = out_dir or C.DATA_DIR
    rng = np.random.default_rng(seed)
    users = _installs(rng)
    obs_end = pd.Timestamp(C.OBS_END)
    exp = C.EXPERIMENT
    ev: list[tuple] = []
    truth_rows = []
    for u in users.itertuples(index=False):
        # Would this user be enrolled? Re-simulate without assignment to read the signup time.
        probe = simulate_user(u, None, seed, obs_end)
        signup = next((e[1] for e in probe if e[2] == "signup"), None)
        if signup is not None and exp["start"] <= signup.date() <= exp["end"]:
            arm = np.random.default_rng([seed, int(u.user_id), 7]).random() < 0.5  # independent coin
            ctrl = simulate_user(u, False, seed, obs_end)
            trt = simulate_user(u, True, seed, obs_end)
            truth_rows.append(("treatment" if arm else "control", _activated_7d(ctrl), _activated_7d(trt)))
            ev.extend(trt if arm else ctrl)
        else:
            ev.extend(probe)
    # Globally unique attempt ids: (user_id, per-user attempt number).
    ev = [(uid, ts, name, None if k is None else int(uid) * 10_000 + k, var, sc) for uid, ts, name, k, var, sc in ev]

    events = pd.DataFrame(ev, columns=["user_id", "event_ts", "event_name", "attempt_id", "variant", "score"])

    # Data-quality noise, injected on purpose: duplicated rows (client retries) and lost quiz_start events.
    nz = C.NOISE
    completed_attempts = events.loc[events["event_name"] == "quiz_complete", "attempt_id"].to_numpy()
    lost = rng.choice(completed_attempts, size=int(len(completed_attempts) * nz["dropped_start_rate"]), replace=False)
    events = events[~((events["event_name"] == "quiz_start") & events["attempt_id"].isin(lost))]
    dups = events.sample(frac=nz["duplicate_rate"], random_state=seed)
    events = pd.concat([events, dups]).sort_values(["event_ts", "user_id"], kind="stable").reset_index(drop=True)
    events.insert(0, "event_id", np.arange(1, len(events) + 1))
    events["attempt_id"] = events["attempt_id"].astype("Int64")
    events["score"] = events["score"].astype("Int64")

    out.mkdir(parents=True, exist_ok=True)
    users.to_csv(out / "users.csv", index=False, date_format="%Y-%m-%d %H:%M:%S")
    events.to_csv(out / "events.csv.gz", index=False, date_format="%Y-%m-%d %H:%M:%S",
                  compression={"method": "gzip", "mtime": 0})

    tr = pd.DataFrame(truth_rows, columns=["variant", "y0", "y1"])
    truth = {
        "note": "Known only because the data is simulated: every assigned user was simulated under both arms with "
                "the same random stream, so their 7-day activation under control and under treatment is known. "
                "The difference of the two averages is the true effect for these users. Real experiments never "
                "observe both outcomes.",
        "assigned_users": int(len(tr)),
        "true_rate_control_all_assigned": float(tr["y0"].mean()),
        "true_rate_treatment_all_assigned": float(tr["y1"].mean()),
        "true_effect_pp": float((tr["y1"].mean() - tr["y0"].mean()) * 100),
        "injected_duplicates": int(len(dups)),
        "injected_lost_quiz_starts": int(len(lost)),
    }
    (out / "simulation_truth.json").write_text(json.dumps(truth, indent=2), encoding="utf-8")
    summary = {"users": int(len(users)), "events": int(len(events)), **truth}
    return summary


if __name__ == "__main__":
    print(json.dumps(main(), indent=2))
