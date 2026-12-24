from datetime import date, datetime

import duckdb
import pandas as pd
import pytest

from growthlens.pipeline import run_sql

# A small, fully controlled window for SQL tests: Mon 5 Jan 2026 .. Sun 15 Feb 2026 (6 weeks).
START = date(2026, 1, 5)
LAST = date(2026, 2, 15)
OBS_END = datetime(2026, 2, 15, 23, 59, 59)


class Log:
    """Builds raw_users / raw_events for a fixture scenario."""

    def __init__(self):
        self.users, self.events = [], []

    def user(self, uid, install, channel="Organic"):
        ts = pd.Timestamp(install)
        self.users.append((uid, ts, channel))
        self.ev(uid, ts, "app_install")
        return self

    def ev(self, uid, ts, name, attempt=None, variant=None):
        self.events.append((uid, pd.Timestamp(ts), name, attempt, variant, None))
        return self

    def quiz(self, uid, ts, attempt, complete=True):
        self.ev(uid, ts, "quiz_start", attempt)
        if complete:
            self.ev(uid, pd.Timestamp(ts) + pd.Timedelta(minutes=10), "quiz_complete", attempt)
        return self

    def run(self, costs=None) -> duckdb.DuckDBPyConnection:
        con = duckdb.connect()
        ev = pd.DataFrame(self.events, columns=["user_id", "event_ts", "event_name", "attempt_id", "variant", "score"])
        ev.insert(0, "event_id", range(1, len(ev) + 1))
        ev["attempt_id"] = ev["attempt_id"].astype("Int64")
        ev["score"] = ev["score"].astype("Int64")
        us = pd.DataFrame(self.users, columns=["user_id", "install_ts", "channel"])
        con.register("ev_df", ev)
        con.register("us_df", us)
        con.execute("CREATE TABLE raw_events AS SELECT * FROM ev_df; CREATE TABLE raw_users AS SELECT * FROM us_df")
        chans = {c: 10.0 for c in us["channel"].unique()}
        run_sql(con, START, LAST, OBS_END, costs or chans)
        return con


@pytest.fixture
def log():
    return Log()


def one(con, sql, *params):
    return con.execute(sql, list(params)).fetchone()
