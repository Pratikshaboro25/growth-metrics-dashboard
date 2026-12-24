"""Funnel ordering, windows, unique-user counting and data-quality handling."""

from tests.conftest import one


def _scenario(log):
    # 1: clean path, activated with a second quiz
    log.user(1, "2026-01-10 09:00").ev(1, "2026-01-10 09:05", "signup").quiz(1, "2026-01-10 09:10", 11).quiz(1, "2026-01-11 10:00", 12)
    # 2: quiz events logged BEFORE signup -> out of order, so not a funnel quiz (and no quiz after signup)
    log.user(2, "2026-01-10 09:00").quiz(2, "2026-01-10 09:01", 21).ev(2, "2026-01-10 09:30", "signup")
    # 3: signup duplicated (client retry) -> counted once; activated
    log.user(3, "2026-01-12 08:00").ev(3, "2026-01-12 08:01", "signup").ev(3, "2026-01-12 08:01", "signup").quiz(3, "2026-01-12 09:00", 31)
    # 4: completes a quiz 8 days after install -> outside the 7-day window
    log.user(4, "2026-01-12 08:00").ev(4, "2026-01-12 08:01", "signup").quiz(4, "2026-01-20 09:00", 41)
    # 5: started but never completed
    log.user(5, "2026-01-13 08:00").ev(5, "2026-01-13 08:01", "signup").quiz(5, "2026-01-13 09:00", 51, complete=False)
    # 6: installed 3 days before the end -> not eligible (cannot have had 7 days)
    log.user(6, "2026-02-12 08:00").ev(6, "2026-02-12 08:01", "signup").quiz(6, "2026-02-12 09:00", 61)
    return log.run()


def test_ordered_stages_and_window(log):
    con = _scenario(log)
    rows = {r[0]: r[1:] for r in con.execute(
        "SELECT user_id, eligible, t_signup IS NOT NULL, t_first_start IS NOT NULL, t_first_complete IS NOT NULL, "
        "t_second_complete IS NOT NULL FROM funnel_users").fetchall()}
    assert rows[1] == (True, True, True, True, True)
    assert rows[2] == (True, True, False, False, False)   # quiz before signup does not count
    assert rows[3] == (True, True, True, True, False)
    assert rows[4] == (True, True, False, False, False)   # outside the 7-day window
    assert rows[5] == (True, True, True, False, False)
    assert rows[6][0] is False


def test_stage_timestamps_are_monotonic(log):
    con = _scenario(log)
    bad = one(con, """SELECT COUNT(*) FROM funnel_users WHERE
        t_signup < install_ts OR t_first_start < t_signup OR t_first_complete < t_first_start
        OR t_second_complete < t_first_complete""")[0]
    assert bad == 0


def test_duplicates_removed_and_reported(log):
    con = _scenario(log)
    assert one(con, "SELECT COUNT(*) FROM events WHERE user_id = 3 AND event_name = 'signup'")[0] == 1
    assert one(con, "SELECT value FROM data_quality WHERE check_name = 'duplicate_rows_removed'")[0] == 1


def test_completes_without_start_flagged(log):
    log.user(1, "2026-01-10 09:00").ev(1, "2026-01-10 09:05", "signup").ev(1, "2026-01-10 09:20", "quiz_complete", 99)
    con = log.run()
    assert one(con, "SELECT value FROM data_quality WHERE check_name = 'completes_without_start'")[0] == 1
    # Without a recorded start after signup, the strict funnel does not count the completion.
    assert one(con, "SELECT t_first_complete FROM funnel_users WHERE user_id = 1")[0] is None
