"""Every assumption that shapes the simulated data or the analysis lives here.

QuizLoop is fictional. The data is SIMULATED; costs are ASSUMPTIONS, not real marketing spend.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
SQL_DIR = ROOT / "sql"
DASHBOARD_DIR = ROOT / "dashboard"

SEED = 42

# Observation window: installs and activity are observed from START to OBS_END (inclusive, 16 full weeks).
START = date(2026, 6, 1)                      # Monday
N_DAYS = 112                                  # 16 weeks
LAST_DATE = START + timedelta(days=N_DAYS - 1)  # 2026-09-20, a Sunday
OBS_END = datetime.combine(LAST_DATE, datetime.max.time()).replace(microsecond=0)  # 2026-09-20 23:59:59

# Acquisition channels. share = mix of installs; quality multiplies signup, first-quiz and return propensity.
# cpi_inr = ASSUMED cost per install in rupees (simulated, for illustrating unit economics only).
CHANNELS = {
    "Instagram ads":   {"share": 0.35, "quality": 0.80, "cpi_inr": 48.0},
    "Google search":   {"share": 0.25, "quality": 1.10, "cpi_inr": 72.0},
    "YouTube":         {"share": 0.25, "quality": 1.00, "cpi_inr": 55.0},
    "Friend referral": {"share": 0.15, "quality": 1.30, "cpi_inr": 35.0},  # referral reward per install
}

# Daily installs: weekly base grows linearly; weekday multipliers (Mon..Sun).
INSTALLS_WEEK0 = 230
INSTALLS_WEEKLY_GROWTH = 15
WEEKDAY_FACTOR = (1.05, 1.0, 1.0, 0.95, 0.9, 1.0, 1.1)

# Funnel propensities (before channel quality).
P_SIGNUP = 0.68
P_ONBOARD = 0.80
P_FIRST_START_7D = 0.60
P_FIRST_COMPLETE = 0.70

# Experiment: personalised first quiz (treatment) vs generic first quiz (control).
# Users are randomised 50/50 at signup, for signups between EXP_START and EXP_END.
EXPERIMENT = {
    "key": "personalised_first_quiz",
    "start": date(2026, 6, 8),
    "end": date(2026, 9, 6),   # last signup day; leaves 14 days for the D14 guardrail
    "treatment_start_mult": 1.10,     # simulated true effect on starting a first quiz
    "treatment_complete_add": 0.03,   # simulated true effect on finishing it (absolute)
}

# Predefined experiment plan: hypothesis, metrics, windows, thresholds and decision rule, fixed in code before the
# analysis is run. It is not a formal preregistration with an independent registry.
EXPERIMENT_PLAN = {
    "hypothesis": (
        "Showing a first quiz personalised to the exam the user selected during onboarding will increase the "
        "share of newly signed-up users who complete a quiz within 7 days, because the first question set "
        "feels relevant immediately."
    ),
    "unit": "user, randomised 50/50 at signup",
    "primary_metric": "activation_7d: completed at least one quiz within 7 days (168 h) of assignment",
    "guardrails": {
        "d7_retention": "active (started a quiz) on day 7 after assignment",
        "d14_retention": "active (started a quiz) on day 14 after assignment",
    },
    "primary_window_days": 7,     # outcome window after the last user is enrolled
    "guardrail_window_days": 14,  # longest guardrail window (D14 retention)
    "alpha": 0.05,
    "srm_alpha": 0.001,
    "planned_mde_pp": 5.0,
    "planned_baseline": 0.35,   # pre-experiment estimate of 7-day activation among signups
    "planned_power": 0.80,
    "decision_rule": {
        "invalid": "SRM check fails (p < 0.001): do not interpret, investigate assignment",
        "ship": "primary lift > 0 with p < 0.05, and no guardrail significantly worse",
        "reject": "primary lift significantly negative, or any guardrail significantly worse (95% CI upper bound < 0)",
        "iterate": "otherwise: no significant effect; refine the idea or test a larger change",
    },
}

# Engagement after the first quiz: daily probability of being active.
ENGAGEMENT = {
    "activated_peak": 0.42, "engaged_peak": 0.16, "decay_days": 9.0, "floor": 0.025,
    "dormant_return": 0.004,          # signed-up users who never started a quiz
    "campaign_dates": (date(2026, 9, 1), date(2026, 9, 7)),  # "Mock exam week" re-engagement push (simulated)
    "campaign_mult": 2.2,
}

# Data quality noise injected on purpose so the pipeline has to handle it.
NOISE = {"duplicate_rate": 0.004, "dropped_start_rate": 0.003}

# Analysis windows.
ACTIVATION_WINDOW_H = 168
FUNNEL_WINDOW_H = 168
RETENTION_DAYS = (1, 7, 30)
MAU_WINDOW = 28
