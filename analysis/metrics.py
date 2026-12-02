"""
Compute product metrics from the simulated QuizLoop event log and
write them to dashboard/data.json for the dashboard to show.

Metrics:
  1. Activation funnel  (install -> sign up -> start quiz -> finish quiz)
  2. Weekly signups and activation rate
  3. Weekly retention cohorts (share of each signup week still active in week N)
  4. Channel quality (activation and week-4 retention by acquisition channel)
  5. A/B test: does a personalised first quiz raise activation? (two-proportion z-test)
"""
import json
import math
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
users = pd.read_csv(ROOT / "data/users.csv", parse_dates=["signup_date"])
events = pd.read_csv(ROOT / "data/events.csv", parse_dates=["event_date"])

STEPS = ["install", "signed_up", "started_quiz", "finished_quiz"]
LABELS = ["Installed", "Signed up", "Started a quiz", "Finished a quiz"]

# ---------- 1. Funnel ----------
reached = {s: events.loc[events.event == s, "user_id"].nunique() for s in STEPS}
funnel = [
    {"step": LABELS[i], "users": int(reached[s]),
     "pct_of_start": round(reached[s] / reached["install"] * 100, 1),
     "pct_of_prev": round(reached[s] / reached[STEPS[i - 1]] * 100, 1) if i else 100.0}
    for i, s in enumerate(STEPS)
]

activated = set(events.loc[events.event == "finished_quiz", "user_id"])
users["activated"] = users.user_id.isin(activated)

# ---------- 2. Weekly signups ----------
start = users.signup_date.min()
users["cohort_week"] = ((users.signup_date - start).dt.days // 7).astype(int)
weekly = (users.groupby("cohort_week")
          .agg(signups=("user_id", "count"), activated=("activated", "sum"))
          .reset_index())
weekly["activation_rate"] = (weekly.activated / weekly.signups * 100).round(1)
weekly["label"] = [(start + pd.Timedelta(weeks=int(w))).strftime("%d %b") for w in weekly.cohort_week]

# ---------- 3. Retention cohorts ----------
ev = events.merge(users[["user_id", "signup_date", "cohort_week"]], on="user_id")
ev["week_n"] = ((ev.event_date - ev.signup_date).dt.days // 7).astype(int)
active = ev[ev.week_n >= 1].groupby(["cohort_week", "week_n"]).user_id.nunique()
last_week = int(((events.event_date.max() - start).days) // 7)
cohorts = []
for cw, size in users.groupby("cohort_week").size().items():
    row = []
    for n in range(1, 9):
        if cw + n > last_week:  # this cohort hasn't reached week n yet
            row.append(None)
        else:
            row.append(round(active.get((cw, n), 0) / size * 100, 1))
    cohorts.append({"label": weekly.label[cw], "size": int(size), "weeks": row})

# ---------- 4. Channels ----------
w4 = set(ev.loc[ev.week_n == 4, "user_id"])
users["retained_w4"] = users.user_id.isin(w4)
mature = users[users.cohort_week <= last_week - 4]
ch = users.groupby("channel").agg(users=("user_id", "count"), activation=("activated", "mean"))
ch["w4_retention"] = mature.groupby("channel").retained_w4.mean()
channels = [{"channel": k, "users": int(r.users),
             "activation": round(r.activation * 100, 1),
             "w4_retention": round(r.w4_retention * 100, 1)}
            for k, r in ch.sort_values("activation", ascending=False).iterrows()]

# ---------- 5. A/B test ----------
ab = users.groupby("ab_variant").activated.agg(["sum", "count"])
xa, na = int(ab.loc["A", "sum"]), int(ab.loc["A", "count"])
xb, nb = int(ab.loc["B", "sum"]), int(ab.loc["B", "count"])
pa, pb = xa / na, xb / nb
p = (xa + xb) / (na + nb)
z = (pb - pa) / math.sqrt(p * (1 - p) * (1 / na + 1 / nb))
p_value = 2 * (1 - 0.5 * (1 + math.erf(abs(z) / math.sqrt(2))))
se = math.sqrt(pa * (1 - pa) / na + pb * (1 - pb) / nb)
abtest = {
    "name": "Personalised first quiz",
    "A": {"users": na, "activated": xa, "rate": round(pa * 100, 1)},
    "B": {"users": nb, "activated": xb, "rate": round(pb * 100, 1)},
    "abs_lift_pts": round((pb - pa) * 100, 1),
    "rel_lift_pct": round((pb / pa - 1) * 100, 1),
    "ci95_pts": [round((pb - pa - 1.96 * se) * 100, 1), round((pb - pa + 1.96 * se) * 100, 1)],
    "z": round(z, 2),
    "p_value": round(p_value, 5),
    "significant": bool(p_value < 0.05),
}

# ---------- KPIs ----------
kpis = {
    "total_users": int(len(users)),
    "activation_rate": round(users.activated.mean() * 100, 1),
    "w1_retention": round(sum(c["weeks"][0] * c["size"] for c in cohorts if c["weeks"][0] is not None)
                          / sum(c["size"] for c in cohorts if c["weeks"][0] is not None), 1),
    "w4_retention": round(mature.retained_w4.mean() * 100, 1),
}

out = {"simulated": True, "kpis": kpis, "funnel": funnel,
       "weekly": weekly[["label", "signups", "activation_rate"]].to_dict("records"),
       "cohorts": cohorts, "channels": channels, "abtest": abtest}
(ROOT / "dashboard/data.json").write_text(json.dumps(out, indent=2))
# Same data as a script, so the dashboard also opens straight from your file system (no server needed)
(ROOT / "dashboard/data.js").write_text("window.DATA = " + json.dumps(out) + ";\n")
print(json.dumps({"kpis": kpis, "abtest": abtest}, indent=2))
