"""Retention conventions, right-censoring, cohorts, activity metrics and lifecycle."""

from tests.conftest import one


def test_day_n_exact_and_censoring(log):
    # User 1 installed Jan 5, active on day 1 and day 7 exactly.
    log.user(1, "2026-01-05 10:00").ev(1, "2026-01-05 10:01", "signup").quiz(1, "2026-01-06 09:00", 1).quiz(1, "2026-01-12 20:00", 2)
    # User 2 active on day 8 only: not D7-retained.
    log.user(2, "2026-01-05 10:00").ev(2, "2026-01-05 10:01", "signup").quiz(2, "2026-01-13 09:00", 3)
    # User 3 installed Feb 10: D1 observable, D7 not (Feb 17 > Feb 15).
    log.user(3, "2026-02-10 10:00").ev(3, "2026-02-10 10:01", "signup")
    con = log.run()
    r = {(u, n): (e, k) for u, n, e, k in con.execute(
        "SELECT user_id, day_n, eligible, retained FROM retention_daily WHERE day_n IN (1, 7, 30)").fetchall()}
    assert r[(1, 1)] == (True, True) and r[(1, 7)] == (True, True)
    assert r[(2, 7)] == (True, False)
    assert r[(3, 1)] == (True, False)
    assert r[(3, 7)][0] is False and r[(3, 30)][0] is False   # censored: not eligible, not "inactive"
    d7 = one(con, "SELECT eligible_users, retained_users, retention FROM retention_curve WHERE channel = 'All' AND day_n = 7")
    assert d7 == (2, 1, 0.5)   # user 3 excluded from the denominator


def test_cohort_cell_suppressed_until_every_user_observed(log):
    # Cohort week of Feb 9: users installed Feb 9 and Feb 15. Week 0 ends Feb 15 for the first, Feb 21 for the second.
    log.user(1, "2026-02-09 10:00").user(2, "2026-02-15 10:00")
    log.user(3, "2026-01-05 10:00")
    con = log.run()
    cell = one(con, "SELECT cohort_size, eligible_users, retention FROM cohort_weekly "
                    "WHERE channel = 'All' AND cohort_week = DATE '2026-02-09' AND week_k = 0")
    assert cell == (2, 1, None)
    full = one(con, "SELECT retention FROM cohort_weekly WHERE channel = 'All' AND cohort_week = DATE '2026-01-05' AND week_k = 1")
    assert full[0] == 0.0   # fully observed zero is a real 0, not missing


def test_dau_wau_mau_and_new_vs_returning(log):
    log.user(1, "2026-02-01 08:00").quiz(1, "2026-02-01 09:00", 1).quiz(1, "2026-02-10 09:00", 2)
    log.user(2, "2026-02-10 08:00").quiz(2, "2026-02-10 09:00", 3)
    log.user(3, "2026-01-05 08:00").quiz(3, "2026-01-20 09:00", 4)   # 21 days before Feb 10
    con = log.run()
    row = one(con, "SELECT dau, dau_new, dau_returning, wau, mau FROM activity_daily "
                   "WHERE channel = 'All' AND date = DATE '2026-02-10'")
    # DAU: users 1 and 2; new: user 2 (installed that day); WAU [Feb 4, Feb 10]: 1 and 2; MAU [Jan 14, Feb 10]: 1, 2, 3
    assert row == (2, 1, 1, 2, 3)
    early = one(con, "SELECT wau, mau FROM activity_daily WHERE channel = 'All' AND date = DATE '2026-01-08'")
    assert early == (None, None)   # trailing windows not yet fully inside the data


def test_mau_window_boundary_is_28_days(log):
    log.user(1, "2026-01-05 08:00").quiz(1, "2026-01-12 09:00", 1)
    con = log.run()
    mau = lambda d: one(con, f"SELECT mau FROM activity_daily WHERE channel = 'All' AND date = DATE '{d}'")[0]  # noqa: E731
    assert mau("2026-02-08") == 1   # Jan 12 + 27 days
    assert mau("2026-02-09") == 0   # 28 days later: outside the window
    wau = lambda d: one(con, f"SELECT wau FROM activity_daily WHERE channel = 'All' AND date = DATE '{d}'")[0]  # noqa: E731
    assert wau("2026-01-18") == 1 and wau("2026-01-19") == 0


def test_lifecycle_states(log):
    # Weeks start Jan 5, 12, 19, 26, Feb 2, ...
    u = log.user(1, "2026-01-05 08:00")
    u.quiz(1, "2026-01-06 09:00", 1).quiz(1, "2026-01-13 09:00", 2).quiz(1, "2026-01-27 09:00", 3)
    con = log.run()
    rows = {str(w): (n, r, s, c) for w, n, r, s, c in con.execute(
        "SELECT week, new_users, retained_users, resurrected_users, churned_users FROM lifecycle_weekly WHERE channel='All'").fetchall()}
    assert rows["2026-01-05"] == (1, 0, 0, 0)
    assert rows["2026-01-12"] == (0, 1, 0, 0)
    assert rows["2026-01-19"] == (0, 0, 0, 1)
    assert rows["2026-01-26"] == (0, 0, 1, 0)
    assert rows["2026-02-02"] == (0, 0, 0, 1)
