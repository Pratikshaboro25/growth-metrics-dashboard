"""Checks on the committed dataset and outputs that the dashboard and README rely on."""

import gzip
import hashlib
import json

import pandas as pd
import pytest

from growthlens import config as C
from growthlens import generate, pipeline

SUMMARY = json.loads((C.DATA_DIR / "processed" / "summary.json").read_text())


def _payload():
    js = (C.DASHBOARD_DIR / "data.js").read_text()
    return json.loads(js[js.index("{"): js.rindex("}") + 1])


def test_generator_is_deterministic(tmp_path):
    generate.main(out_dir=tmp_path)
    for name in ("users.csv", "events.csv.gz", "simulation_truth.json"):
        generated = (tmp_path / name).read_bytes()
        committed = (C.DATA_DIR / name).read_bytes()
        # gzip encoding can vary with the platform zlib version; compare event CSV bytes.
        if name.endswith(".gz"):
            generated = gzip.decompress(generated)
            committed = gzip.decompress(committed)
        a = hashlib.sha256(generated).hexdigest()
        b = hashlib.sha256(committed).hexdigest()
        assert a == b, f"{name} differs from the committed file"


def test_pipeline_reproduces_committed_outputs():
    con = pipeline.connect()
    pipeline.run_sql(con)
    fresh = pipeline.build(con)
    assert json.loads(json.dumps(fresh, default=str)) == _payload()


def test_funnel_is_monotone_and_activation_consistent():
    f = SUMMARY["funnel_all"]
    users = [s["users"] for s in f]
    assert users == sorted(users, reverse=True)
    assert SUMMARY["kpis_all"]["activation_rate"] == pytest.approx(f[3]["users"] / f[0]["users"], abs=1e-4)


def test_channels_sum_to_total():
    ch = SUMMARY["channels"]
    assert sum(c["installs"] for c in ch) == SUMMARY["kpis_all"]["installs"]
    assert sum(c["d30_eligible"] for c in ch) == SUMMARY["kpis_all"]["d30_eligible"]


def test_no_events_after_observation_end_and_quality_counts():
    dq = SUMMARY["data_quality"]
    truth = json.loads((C.DATA_DIR / "simulation_truth.json").read_text())
    assert dq["events_after_obs_end"] == 0
    assert dq["duplicate_rows_removed"] == truth["injected_duplicates"]
    assert dq["completes_without_start"] == truth["injected_lost_quiz_starts"]


def test_experiment_itt_counts_every_assigned_user():
    events = pd.read_csv(C.DATA_DIR / "events.csv.gz", usecols=["user_id", "event_name"])
    assigned = events.loc[events["event_name"] == "experiment_assigned", "user_id"].nunique()
    p = SUMMARY["experiment"]["primary"]
    assert p["n_c"] + p["n_t"] == assigned
    srm = SUMMARY["experiment"]["srm"]
    assert srm["n_control"] + srm["n_treatment"] == assigned


def test_d30_only_counts_users_with_30_days_observed():
    users = pd.read_csv(C.DATA_DIR / "users.csv", parse_dates=["install_ts"])
    eligible = (users["install_ts"].dt.normalize() + pd.Timedelta(days=30) <= pd.Timestamp(C.LAST_DATE)).sum()
    assert SUMMARY["kpis_all"]["d30_eligible"] == eligible


def test_reported_decision_follows_the_rule():
    ex = SUMMARY["experiment"]
    p = ex["primary"]
    if ex["srm"]["srm_detected"]:
        expected = "INVALID"
    elif any(g["ci_high"] < 0 for g in ex["guardrails"]) or (p["p_value"] < 0.05 and p["diff"] < 0):
        expected = "REJECT"
    elif p["p_value"] < 0.05:
        expected = "SHIP"
    else:
        expected = "ITERATE"
    assert ex["decision"]["decision"] == expected
