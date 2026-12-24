"""Intent-to-treat: every assigned user stays in the denominator of their assigned arm."""

from tests.conftest import one


def test_itt_keeps_users_who_never_engaged(log):
    log.user(1, "2026-01-10 08:00").ev(1, "2026-01-10 08:01", "signup").ev(1, "2026-01-10 08:01", "experiment_assigned", variant="treatment")
    log.quiz(1, "2026-01-10 09:00", 1)
    log.user(2, "2026-01-10 08:00").ev(2, "2026-01-10 08:01", "signup").ev(2, "2026-01-10 08:01", "experiment_assigned", variant="treatment")
    log.user(3, "2026-01-10 08:00").ev(3, "2026-01-10 08:01", "signup").ev(3, "2026-01-10 08:01", "experiment_assigned", variant="control")
    log.quiz(3, "2026-01-18 09:00", 2)   # after the 7-day window
    con = log.run()
    t = one(con, "SELECT assigned, n_primary, x_primary FROM experiment_summary WHERE variant = 'treatment'")
    c = one(con, "SELECT assigned, n_primary, x_primary FROM experiment_summary WHERE variant = 'control'")
    assert t == (2, 2, 1)
    assert c == (1, 1, 0)


def test_late_assignment_not_eligible_for_primary(log):
    log.user(1, "2026-02-12 08:00").ev(1, "2026-02-12 08:01", "signup").ev(1, "2026-02-12 08:01", "experiment_assigned", variant="control")
    con = log.run()
    assert one(con, "SELECT assigned, n_primary FROM experiment_summary")[0:2] == (1, 0)
