"""Run the GrowthLens pipeline: simulated event log -> DuckDB SQL -> statistics -> dashboard data.

Run:  python -m growthlens.pipeline        (add --regenerate to rebuild the simulated data first)

Outputs
  dashboard/data.js          window.GROWTHLENS = {...}  (the static dashboard reads this; no server needed)
  data/processed/summary.json  headline numbers used in the README and checked by tests
"""

from __future__ import annotations

import argparse
import json
import math

import duckdb
import pandas as pd

from . import config as C
from . import stats

SQL_FILES = ("00_base.sql", "01_funnel.sql", "02_activity.sql", "03_retention.sql", "04_lifecycle.sql",
             "05_channels_experiment.sql")
CHANNELS = list(C.CHANNELS)
DIMS = ["All", *CHANNELS]

# Recommended next experiments. Reach is computed from the data; Impact, Confidence and Effort are
# ASSUMPTIONS (RICE: Reach x Impact x Confidence / Effort). Impact uses the usual 0.25 / 0.5 / 1 / 2 / 3 scale.
NEXT_EXPERIMENTS = [
    {
        "key": "second_quiz_nudge",
        "name": "Day-1 'finish your next quiz' reminder",
        "target_stage": "completed a quiz -> completed a second quiz",
        "hypothesis": "A reminder 20-24 h after the first completed quiz, linking to a short follow-up quiz on the "
                      "same exam topic, will raise the share of activated users who complete a second quiz within 7 days.",
        "primary_kpi": "Second quiz completed within 7 days of install (among activated users)",
        "guardrails": ["Notification opt-out rate", "D7 retention"],
        "impact": 1.0, "confidence": 0.8, "effort_weeks": 1.0,
    },
    {
        "key": "one_tap_signup",
        "name": "One-tap signup (Google / phone OTP)",
        "target_stage": "install -> signup",
        "hypothesis": "Replacing the email-and-password form with one-tap signup will raise install-to-signup "
                      "conversion, because fewer steps stand between install and the first quiz.",
        "primary_kpi": "Signup within 24 h of install (among installs)",
        "guardrails": ["Activation rate among signups", "Duplicate / fake account rate"],
        "impact": 1.0, "confidence": 0.5, "effort_weeks": 3.0,
    },
    {
        "key": "autostart_first_quiz",
        "name": "Auto-start a 5-question personalised quiz after onboarding",
        "target_stage": "signup -> started a quiz",
        "hypothesis": "Starting a short quiz on the user's chosen exam automatically, instead of showing a quiz list, "
                      "will raise the share of signups who complete a quiz within 7 days. This iterates on the "
                      "personalised-first-quiz test, whose result was positive but not significant.",
        "primary_kpi": "Activation: quiz completed within 7 days of signup (among signups)",
        "guardrails": ["D7 retention", "Quiz completion rate"],
        "impact": 2.0, "confidence": 0.5, "effort_weeks": 2.0,
    },
]


def connect() -> duckdb.DuckDBPyConnection:
    con = duckdb.connect()
    con.execute(f"""
        CREATE TABLE raw_events AS
        SELECT event_id, user_id, CAST(event_ts AS TIMESTAMP) AS event_ts, event_name,
               CAST(attempt_id AS BIGINT) AS attempt_id, variant, CAST(score AS INT) AS score
        FROM read_csv('{(C.DATA_DIR / 'events.csv.gz').as_posix()}', header = true, all_varchar = true);
        CREATE TABLE raw_users AS
        SELECT CAST(user_id AS BIGINT) AS user_id, CAST(install_ts AS TIMESTAMP) AS install_ts, channel
        FROM read_csv('{(C.DATA_DIR / 'users.csv').as_posix()}', header = true, all_varchar = true);
    """)
    con.execute("ALTER TABLE raw_events ALTER event_id TYPE BIGINT; ALTER TABLE raw_events ALTER user_id TYPE BIGINT;")
    return con


def run_sql(con: duckdb.DuckDBPyConnection, start=C.START, last_date=C.LAST_DATE, obs_end=C.OBS_END,
            costs: dict | None = None) -> None:
    """Run every SQL file. Expects raw_events and raw_users tables. Window and costs can be overridden (tests)."""
    con.execute("CREATE OR REPLACE TABLE params AS SELECT ?::DATE AS start_date, ?::DATE AS last_date, ?::TIMESTAMP AS obs_end",
                [start, last_date, obs_end])
    costs = costs or {k: v["cpi_inr"] for k, v in C.CHANNELS.items()}
    con.execute("CREATE OR REPLACE TABLE channel_costs(channel VARCHAR, cpi_inr DOUBLE)")
    con.executemany("INSERT INTO channel_costs VALUES (?, ?)", list(costs.items()))
    for f in SQL_FILES:
        con.execute((C.SQL_DIR / f).read_text(encoding="utf-8"))


def _r(x, nd=6):
    if x is None or (isinstance(x, float) and (math.isnan(x) or math.isinf(x))):
        return None
    return round(float(x), nd)


def _records(df: pd.DataFrame) -> list[dict]:
    out = df.copy()
    for c in out.columns:
        if pd.api.types.is_datetime64_any_dtype(out[c]):
            out[c] = out[c].dt.strftime("%Y-%m-%d")
        elif out[c].dtype == object:
            out[c] = out[c].map(lambda v: v.isoformat() if hasattr(v, "isoformat") else v)
    out = out.astype(object).where(out.notna(), None)
    return [{k: (_r(v) if isinstance(v, float) else v) for k, v in row.items()} for row in out.to_dict("records")]


def funnel_for(fu: pd.DataFrame) -> list[dict]:
    el = fu[fu["eligible"]]
    stages = [
        ("Installed", len(el)),
        ("Signed up", int(el["t_signup"].notna().sum())),
        ("Started a quiz", int(el["t_first_start"].notna().sum())),
        ("Completed a quiz (activated)", int(el["t_first_complete"].notna().sum())),
        ("Completed a second quiz", int(el["t_second_complete"].notna().sum())),
    ]
    out, prev = [], None
    for name, n in stages:
        out.append({"stage": name, "users": n,
                    "pct_of_installs": _r(n / stages[0][1] if stages[0][1] else None),
                    "pct_of_previous": _r(n / prev if prev else (1.0 if prev is None else None)),
                    "dropped": None if prev is None else prev - n})
        prev = n
    return out


def time_to_activation(fu: pd.DataFrame) -> dict:
    a = fu[fu["eligible"] & fu["t_first_complete"].notna()]
    hours = (a["t_first_complete"] - a["t_signup"]).dt.total_seconds() / 3600
    bins = [0, 1, 24, 72, 168.0001]
    labels = ["< 1 hour", "1-24 hours", "1-3 days", "3-7 days"]
    counts = pd.cut(hours, bins=bins, labels=labels, right=False).value_counts().reindex(labels).fillna(0).astype(int)
    return {"activated_users": int(len(a)), "median_hours": _r(hours.median(), 2), "p75_hours": _r(hours.quantile(0.75), 2),
            "buckets": [{"bucket": k, "users": int(v), "share": _r(v / len(a)) if len(a) else None} for k, v in counts.items()]}


def _campaign_effect(lf: pd.DataFrame) -> dict:
    """Resurrected users in the simulated 'mock exam week' vs the average of the 4 weeks before it."""
    lf = lf.sort_values("week").reset_index(drop=True)
    first = pd.Timestamp(C.ENGAGEMENT["campaign_dates"][0])
    wk = first - pd.Timedelta(days=first.day_of_week)  # Monday of the campaign week
    idx = int(lf.index[pd.to_datetime(lf["week"]) == wk][0])
    before = lf.loc[idx - 4: idx - 1, "resurrected_users"].mean()
    return {"week": wk.strftime("%Y-%m-%d"), "resurrected": int(lf.loc[idx, "resurrected_users"]),
            "avg_resurrected_prior_4_weeks": _r(before, 1)}


def build(con: duckdb.DuckDBPyConnection) -> dict:
    q = lambda sql: con.execute(sql).df()  # noqa: E731
    fu = q("SELECT * FROM funnel_users")
    onb = q("SELECT * FROM onboarding")
    act = q("SELECT * FROM activity_daily")
    inst = q("SELECT * FROM installs_daily")
    eng = q("SELECT * FROM engagement_weekly")
    curve = q("SELECT * FROM retention_curve")
    coh = q("SELECT * FROM cohort_weekly")
    life = q("SELECT * FROM lifecycle_weekly")
    seg = q("SELECT * FROM engagement_segments")
    ch = q("SELECT * FROM channel_summary")
    dq = dict(con.execute("SELECT check_name, value FROM data_quality").fetchall())
    users = q("SELECT * FROM users")

    by_dim = {}
    for dim in DIMS:
        f = fu if dim == "All" else fu[fu["channel"] == dim]
        o = onb if dim == "All" else onb[onb["channel"] == dim]
        a = act[act["channel"] == dim].sort_values("date")
        i = inst[inst["channel"] == dim].sort_values("date")
        e = eng[eng["channel"] == dim].sort_values("week")
        cu = curve[curve["channel"] == dim].sort_values("day_n")
        co = coh[coh["channel"] == dim]
        lf = life[life["channel"] == dim].sort_values("week")
        sg = seg if dim == "All" else seg[seg["channel"] == dim]
        last28 = a.tail(28)
        mau_end = a["mau"].iloc[-1]
        r = cu.set_index("day_n")
        eligible = f[f["eligible"]]
        funnel = funnel_for(f)
        daily = a.merge(i, on=["date", "channel"])[["date", "installs", "installs_7d_avg", "dau", "dau_new", "dau_returning", "wau", "mau"]]
        daily["stickiness"] = daily["dau"] / daily["mau"]
        att = e[["attempts", "completed"]].sum()
        cohorts = []
        for wk, g in co.groupby("cohort_week"):
            g = g.sort_values("week_k")
            cohorts.append({"cohort_week": wk.strftime("%Y-%m-%d"), "size": int(g["cohort_size"].iloc[0]),
                            "cells": [_r(v) for v in g["retention"]]})
        seg_order = ["Power", "Core", "Casual", "Dormant"]
        segs = (sg.groupby("segment").agg(users=("user_id", "size"), avg_active_days=("active_days_28", "mean"),
                                         avg_quizzes=("quizzes_28", "mean")).reindex(seg_order).fillna(0))
        segs["share"] = segs["users"] / segs["users"].sum() if segs["users"].sum() else 0
        by_dim[dim] = {
            "kpis": {
                "installs": int(len(f)),
                "signups": int((users if dim == "All" else users[users["channel"] == dim])["signup_ts"].notna().sum()),
                "activation_rate": _r(eligible["t_first_complete"].notna().mean()),
                "activation_eligible": int(len(eligible)),
                "onboarding_rate": _r(o["onboarded_24h"].mean()),
                "d1": _r(r.loc[1, "retention"]), "d7": _r(r.loc[7, "retention"]), "d30": _r(r.loc[30, "retention"]),
                "d1_eligible": int(r.loc[1, "eligible_users"]), "d7_eligible": int(r.loc[7, "eligible_users"]),
                "d30_eligible": int(r.loc[30, "eligible_users"]),
                "avg_dau_last28": _r(last28["dau"].mean(), 1), "mau_end": int(mau_end),
                "stickiness_last28": _r(last28["dau"].mean() / mau_end if mau_end else None),
                "quiz_completion_rate": _r(att["completed"] / att["attempts"] if att["attempts"] else None),
                "quizzes_per_wau": _r(att["completed"] / e["weekly_active"].sum() if e["weekly_active"].sum() else None, 2),
            },
            "daily": _records(daily),
            "weekly_engagement": _records(e[["week", "attempts", "completed", "weekly_active", "completion_rate", "quizzes_per_active_user"]]),
            "funnel": funnel,
            "time_to_activation": time_to_activation(f),
            "retention_curve": _records(cu[["day_n", "eligible_users", "retained_users", "retention"]]),
            "cohorts": cohorts,
            "lifecycle": _records(lf[["week", "new_users", "retained_users", "resurrected_users", "churned_users",
                                      "active_users", "inactive_users", "quick_ratio"]]),
            "segments": [{"segment": s, "users": int(segs.loc[s, "users"]), "share": _r(segs.loc[s, "share"]),
                          "avg_active_days_28": _r(segs.loc[s, "avg_active_days"], 1),
                          "avg_quizzes_28": _r(segs.loc[s, "avg_quizzes"], 1)} for s in seg_order],
        }

    # ---------------- Acquisition ----------------
    channels = _records(ch)
    paid = ch.set_index("channel")
    scen_rows = []
    base_spend = paid["spend_inr"]

    def project(spend: pd.Series, name: str, note: str):
        installs = spend / paid["cpi_inr"]
        activated = installs * paid["activation_rate"]
        retained = installs * paid["d30_retention"]
        scen_rows.append({"scenario": name, "note": note, "spend_inr": _r(spend.sum(), 0),
                          "projected_installs": _r(installs.sum(), 0), "projected_activated": _r(activated.sum(), 0),
                          "projected_d30_retained": _r(retained.sum(), 0),
                          "cost_per_activated_inr": _r(spend.sum() / activated.sum(), 1),
                          "by_channel": {k: _r(v, 0) for k, v in spend.items()}})

    project(base_spend, "Current mix", "Observed simulated spend and conversion rates.")
    best_paid = paid.drop(index="Friend referral")["cost_per_activated_inr"].idxmin()
    worst_paid = paid.drop(index="Friend referral")["cost_per_activated_inr"].idxmax()
    s = base_spend.copy()
    move = 0.2 * s[worst_paid]
    s[worst_paid] -= move
    s[best_paid] += move
    project(s, f"Shift 20% of {worst_paid} to {best_paid}",
            "Moves 20% of the channel with the highest cost per activated user to the paid channel with the lowest. "
            "Assumes conversion rates and CPI stay constant at the new spend level (no saturation).")
    s = base_spend.copy()
    s["Friend referral"] *= 1.25
    project(s, "Grow referral rewards by 25%",
            "Assumes 25% more referral installs at the same reward cost and conversion. Referral volume depends on "
            "existing users inviting friends, so it cannot simply be bought; treat as an upper bound.")
    s = base_spend.copy()
    s[worst_paid] *= 0.8
    project(s, f"Cut {worst_paid} by 20%", "Saves budget; shows how many activated users the cut would cost.")

    # ---------------- Experiment ----------------
    es = q("SELECT * FROM experiment_summary").set_index("variant")
    plan = C.EXPERIMENT_PLAN
    srm = stats.srm_check(int(es.loc["control", "assigned"]), int(es.loc["treatment", "assigned"]),
                          threshold=plan["srm_alpha"])
    prim = stats.two_proportion_test(int(es.loc["control", "x_primary"]), int(es.loc["control", "n_primary"]),
                                     int(es.loc["treatment", "x_primary"]), int(es.loc["treatment", "n_primary"]), plan["alpha"])
    g7 = stats.two_proportion_test(int(es.loc["control", "x_d7"]), int(es.loc["control", "n_d7"]),
                                   int(es.loc["treatment", "x_d7"]), int(es.loc["treatment", "n_d7"]), plan["alpha"])
    g14 = stats.two_proportion_test(int(es.loc["control", "x_d14"]), int(es.loc["control", "n_d14"]),
                                    int(es.loc["treatment", "x_d14"]), int(es.loc["treatment", "n_d14"]), plan["alpha"])
    decision = stats.decide(prim, {"d7_retention": g7, "d14_retention": g14}, srm, plan["alpha"])
    planned_n = stats.sample_size_per_group(plan["planned_baseline"], plan["planned_mde_pp"] / 100, plan["alpha"], plan["planned_power"])
    truth = json.loads((C.DATA_DIR / "simulation_truth.json").read_text())
    daily_assign = es["assigned"].sum() / ((C.EXPERIMENT["end"] - C.EXPERIMENT["start"]).days + 1)
    experiment = {
        "plan": plan, "window": {"start": C.EXPERIMENT["start"].isoformat(), "end": C.EXPERIMENT["end"].isoformat()},
        "srm": srm,
        "primary": {"metric": "activation_7d", **prim.as_dict()},
        "guardrails": [{"metric": "d7_retention", **g7.as_dict()}, {"metric": "d14_retention", **g14.as_dict()}],
        "decision": decision,
        "planned_n_per_group": planned_n,
        "power_check": {
            "planned_baseline": plan["planned_baseline"], "observed_control_rate": prim.rate_c,
            "mde": plan["planned_mde_pp"] / 100,
            "n_needed_at_observed_baseline": stats.sample_size_per_group(prim.rate_c, plan["planned_mde_pp"] / 100,
                                                                        plan["alpha"], plan["planned_power"]),
            "power_at_achieved_n": stats.power_two_proportions(prim.rate_c, plan["planned_mde_pp"] / 100,
                                                               min(prim.n_c, prim.n_t), plan["alpha"]),
            "note": "Design power for the planned 5 pp MDE at the observed control rate. This is NOT 'observed power' "
                    "computed from the observed effect, which adds no information beyond the p-value.",
        },
        "achieved_n_per_group": {"control": prim.n_c, "treatment": prim.n_t},
        "daily_assigned_users": _r(daily_assign, 1),
        "simulation_truth": {"true_effect": truth["true_effect_pp"] / 100,
                             "ci_contains_truth": bool(prim.ci_low <= truth["true_effect_pp"] / 100 <= prim.ci_high),
                             "note": truth["note"]},
    }

    # ---------------- Product decisions ----------------
    all_f = by_dim["All"]["funnel"]
    drops = [{"from": all_f[i - 1]["stage"], "to": all_f[i]["stage"], "lost_users": all_f[i]["dropped"],
              "conversion": all_f[i]["pct_of_previous"]} for i in range(1, len(all_f))]
    drops_sorted = sorted(drops, key=lambda d: -d["lost_users"])
    eligible_days = (pd.Timestamp(C.LAST_DATE) - pd.Timestamp(C.START)).days + 1 - 7
    per_quarter = 91 / eligible_days
    reach = {
        "second_quiz_nudge": all_f[3]["users"] * per_quarter,          # activated users per quarter
        "one_tap_signup": all_f[0]["users"] * per_quarter,             # installs per quarter
        "autostart_first_quiz": all_f[1]["users"] * per_quarter,       # signups per quarter
    }
    exps = []
    for e in NEXT_EXPERIMENTS:
        rch = reach[e["key"]]
        score = rch * e["impact"] * e["confidence"] / e["effort_weeks"]
        exps.append({**e, "reach_per_quarter": _r(rch, 0), "rice": _r(score, 0)})
    exps.sort(key=lambda x: -x["rice"])
    ret_all = by_dim["All"]
    decisions = {
        "bottlenecks": drops_sorted,
        "observations": {
            "biggest_loss_stage": f"{drops_sorted[0]['from']} -> {drops_sorted[0]['to']}",
            "weakest_conversion_stage": min(drops, key=lambda d: d["conversion"]),
            "d1": ret_all["kpis"]["d1"], "d7": ret_all["kpis"]["d7"], "d30": ret_all["kpis"]["d30"],
            "campaign_week": _campaign_effect(life[life["channel"] == "All"]),
            "second_quiz_rate_among_activated": _r(all_f[4]["users"] / all_f[3]["users"]),
        },
        "experiments": exps,
        "rice_assumptions": "Reach is computed from the simulated data (users per quarter at the targeted stage). "
                            "Impact (0.25-3), Confidence (0-100%) and Effort (person-weeks) are judgement-based assumptions.",
    }

    meta = {
        "product": "QuizLoop (fictional EdTech quiz app)",
        "simulated": True,
        "observation_start": C.START.isoformat(), "observation_end": C.LAST_DATE.isoformat(),
        "users": int(len(users)), "events_clean": int(con.execute("SELECT COUNT(*) FROM events").fetchone()[0]),
        "data_quality": {k: int(v) for k, v in dq.items()},
        "channel_costs_assumed": {k: v["cpi_inr"] for k, v in C.CHANNELS.items()},
        "seed": C.SEED,
    }
    return {"meta": meta, "channels": DIMS, "by_channel": by_dim, "acquisition": {"channels": channels, "scenarios": scen_rows},
            "experiment": experiment, "decisions": decisions}


def write(payload: dict) -> dict:
    C.DASHBOARD_DIR.mkdir(parents=True, exist_ok=True)
    js = "// Generated by growthlens/pipeline.py from SIMULATED data. Do not edit by hand.\n"
    js += "window.GROWTHLENS = " + json.dumps(payload, separators=(",", ":"), default=str) + ";\n"
    (C.DASHBOARD_DIR / "data.js").write_text(js, encoding="utf-8")
    k = payload["by_channel"]["All"]["kpis"]
    ex = payload["experiment"]
    summary = {
        "users": payload["meta"]["users"], "events_clean": payload["meta"]["events_clean"],
        "data_quality": payload["meta"]["data_quality"], "kpis_all": k,
        "funnel_all": payload["by_channel"]["All"]["funnel"],
        "time_to_activation": payload["by_channel"]["All"]["time_to_activation"],
        "channels": payload["acquisition"]["channels"],
        "experiment": {"srm": ex["srm"], "primary": ex["primary"], "guardrails": ex["guardrails"],
                       "decision": ex["decision"], "planned_n_per_group": ex["planned_n_per_group"],
                       "power_check": ex["power_check"],
                       "simulation_truth": ex["simulation_truth"]},
        "experiments_ranked": [{"name": e["name"], "rice": e["rice"], "reach_per_quarter": e["reach_per_quarter"]}
                               for e in payload["decisions"]["experiments"]],
        "bottlenecks": payload["decisions"]["bottlenecks"],
    }
    out = C.DATA_DIR / "processed"
    out.mkdir(parents=True, exist_ok=True)
    (out / "summary.json").write_text(json.dumps(summary, indent=2, default=str), encoding="utf-8")
    return summary


def main(regenerate: bool = False) -> dict:
    if regenerate:
        from . import generate
        generate.main()
    con = connect()
    run_sql(con)
    return write(build(con))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--regenerate", action="store_true")
    s = main(ap.parse_args().regenerate)
    print(json.dumps({k: s[k] for k in ("users", "kpis_all", "experiment")}, indent=2, default=str))
