# GrowthLens

**Product analytics and experimentation for QuizLoop, a fictional exam-prep quiz app.**
GrowthLens takes a raw event log and turns it into product decisions. It covers activation funnels, retention with correct censoring, channel unit economics, an A/B test with SRM checks and guardrails, and an experiment planner.

Built by **[Pratiksha Boro](https://github.com/Pratikshaboro25)**

**Live dashboard:** https://pratikshaboro25.github.io/growth-metrics-dashboard/

> **All data is simulated.** QuizLoop is not a real product. `growthlens/generate.py` creates a reproducible event log (seed 42) so the full workflow can be built, tested and explained end to end. Marketing costs are assumptions. The results demonstrate the method; they are not evidence about a real app.

![Growth Overview](docs/screenshots/1_overview.png)

## What it answers

1. Where do new users drop out before they get value?
2. Do they come back, and is retention measured without right-censoring errors?
3. Which acquisition channel brings users who activate and stay, at what (assumed) cost?
4. Did the personalised first quiz work, and what should we do next?
5. How many users and days does the next experiment need?

## Key findings (simulated data)

| Metric | Value |
|---|---|
| Installs, 1 Jun – 20 Sep 2026 | 5,559 (3,713 signed up) |
| Activation rate (completed a quiz within 7 days of install) | 30.5% of 5,102 eligible installs |
| D1 / D7 / D30 retention | 14.6% / 8.1% / 2.1% |
| Stickiness (avg DAU last 28 days ÷ MAU) | 10.5% (171 / 1,636) |
| Quiz completion rate | 78.2% of started attempts |
| Median time from signup to activation | 4.0 h (75th percentile 36.6 h) |

- **Activation is where the funnel leaks most.**
  - 33% of eligible installs never sign up: 1,687 users, the largest absolute loss.
  - Only 53.9% of signups ever start a quiz, the weakest conversion step.
  - Of users who start a quiz, 84.5% go on to complete one within the window. Getting users to start is the problem; finishing is not.
- **Most retention loss happens in week one.** Day-N retention falls from 14.6% on day 1 to 8.1% on day 7, then flattens towards 2%. A simulated "mock exam week" push brought back 300 resurrected users that week, against 135 a week on average before it.
- **Install volume and user quality differ by channel.**

  | Channel | Activation | D30 retention | Cost per activated user* |
  |---|---|---|---|
  | Friend referral | 46.0% | 3.6% | ₹76 |
  | YouTube | 31.6% | 2.2% | ₹174 |
  | Google search | 35.1% | 2.7% | ₹205 |
  | Instagram ads | 20.5% | 1.0% | ₹234 |

  Instagram ads bring the most installs (1,951) but the weakest users. *Costs are assumed.
- **The personalised first-quiz test was inconclusive (ITERATE), and the simulation shows why.**
  - Activation rose from 44.7% to 47.5% (+2.8 pp, 95% CI −0.8 to +6.4 pp, p = 0.133). The SRM check passed, and neither guardrail showed a statistically significant decline (which is not proof of no harm).
  - The plan assumed a 35% baseline. Control actually activated at 44.7%, which cut design power for a 5 pp effect from the planned 80% to 77%.
  - Because every user was simulated under both arms, the true effect is known: **+5.5 pp**. The confidence interval contains it. The test missed a real effect (a type II error), and the predefined decision rule said *iterate* rather than *no effect*. The lower-than-planned power may have contributed, but it cannot establish why this particular test missed: at any power below 100%, some tests miss a real effect by chance.

## Dashboard

A static site (HTML, CSS, vanilla JavaScript, Chart.js) served by GitHub Pages. It has six sections, a channel filter, a date range, CSV export from every section, and it works on mobile.

| Section | Contents |
|---|---|
| Growth Overview | KPIs; DAU/WAU/MAU; new vs returning actives; installs; weekly engagement; **product decisions and RICE-ranked experiments** |
| Activation & Funnels | Ordered 5-step funnel with drop-off; time to activation; metric definitions; data-quality notes |
| Retention & Engagement | D1/D7/D30; Day-N curve; weekly cohort heatmap; growth accounting (new / retained / resurrected / churned); quick ratio; engagement segments |
| Acquisition Channels | Activation, D7, D30, assumed spend, cost per activated and per D30-retained user; budget scenarios |
| A/B Experiment | Predefined experiment plan; SRM; primary and guardrail effects with CIs; decision; power check; check against the simulated truth |
| Experiment Planner | Sample size, enrolment duration and time to mature results (enrolment + 7-day primary and 14-day guardrail windows) from baseline, MDE, α, power, daily users and traffic share; MDE trade-off curve |

| | |
|---|---|
| ![Activation](docs/screenshots/2_activation.png) | ![Retention](docs/screenshots/3_retention.png) |
| ![Channels](docs/screenshots/4_channels.png) | ![Experiment](docs/screenshots/5_experiment.png) |
| ![Planner](docs/screenshots/6_planner.png) | ![Mobile](docs/screenshots/mobile_overview.png) |

## Metric definitions

All times are in the event log's single timezone. The observation window is 1 Jun to 20 Sep 2026 (16 full weeks). Events after the window are never generated or used.

| Metric | Event | Eligible population and denominator | Window |
|---|---|---|---|
| Active user (day d) | ≥ 1 `quiz_start` on d | n/a | calendar day |
| DAU / WAU / MAU | distinct active users | all users | day d / [d−6, d] / [d−27, d]; WAU and MAU shown only once the window is fully inside the data |
| New vs returning DAU | active on d | installed on d / installed before d | day d |
| Stickiness | avg DAU ÷ MAU | all users | last 28 days |
| Activation rate | first `quiz_complete` at or after the user's first recorded `quiz_start` (itself after signup) | installs observed for a full 7 days (install ≤ end − 168 h) | 168 h from install |
| Funnel | install → signup → started a quiz → completed a quiz → completed a second quiz | same eligible installs; each stage must occur at or after the previous one. **User-level**: the completed quiz need not be the same attempt as the first quiz started | 168 h from install |
| Time to activation | signup → first completed quiz | activated users | hours |
| Quiz completion rate | completed attempts ÷ started attempts (matched by `attempt_id`); the **attempt-level** measure, kept separate from the user-level funnel | attempts started ≥ 2 h before the end | attempt |
| Quizzes per active user | completed quizzes ÷ weekly active users | per Monday-start week | week |
| Day-N retention | active on calendar day install + N | installs whose day N is observed (install + N ≤ last date) | exact day |
| Week-k cohort retention | active on any day 7k to 7k+6 after install | install-week cohort; cell shown only when every user in it is observed | week |
| Growth accounting | new / retained / resurrected / churned / inactive | all users, per week | week |
| Engagement segment | active days in the last 28 days: Power ≥ 10, Core 4–9, Casual 1–3, Dormant 0 | ever-active users installed ≥ 28 days before the end | last 28 days |

**Active, returning and retained are different things.** *Active* is any user doing the core action on a day. *Returning* is an active user who installed on an earlier day. *Retained* is a cohort measure: the share of an install cohort active on a specific day N after install, counted only for users who have reached day N.

**Right-censoring.** A user installed on 10 Sep cannot have D30 retention yet. They are excluded from the D30 denominator (3,677 eligible installs, not 5,559), never counted as churned. Cohort-heatmap cells that are not yet observed for every user are left blank.

## Experimentation methodology

- **Hypothesis:** a first quiz personalised to the exam chosen at onboarding raises 7-day activation, because the first questions feel relevant.
- **Design:** users randomised 50/50 at signup (8 Jun – 6 Sep 2026). **Intent-to-treat**: every assigned user is analysed in their assigned arm, with no filtering on behaviour after assignment.
- **Primary metric:** completed a quiz within 168 h of assignment. **Guardrails:** D7 and D14 retention.
- **Checks and tests:**
  - SRM chi-square test (flag if p < 0.001).
  - Two-sided two-proportion z-test with pooled SE.
  - 95% Wald CI for the difference.
  - Absolute (pp) and relative lift.
- **Decision rule (predefined experiment plan, fixed in code before the analysis was run; not a formal registered preregistration):**
  - **INVALID** if SRM is detected.
  - **REJECT** if the primary metric is significantly worse, or any guardrail's 95% CI upper bound is below 0.
  - **SHIP** if the primary metric is significantly better.
  - **ITERATE** otherwise.
- **Timing:** enrolment ran 8 Jun – 6 Sep; results were mature 14 days later (20 Sep), once the last users had their 7-day primary and 14-day guardrail windows. The planner reports both enrolment duration and time to mature results.
- **Sample size:** n = [z₁₋α/₂ √(2p̄(1−p̄)) + z_power √(p₁(1−p₁)+p₂(1−p₂))]² / (p₂−p₁)². This is the same formula in Python (`growthlens/stats.py`) and in the browser (`dashboard/stats.js`).

**Results**

| Metric | Control | Treatment | Δ | 95% CI | p |
|---|---|---|---|---|---|
| Activation (primary) | 44.7% (657/1,469) | 47.5% (699/1,472) | +2.8 pp | −0.8 to +6.4 pp | 0.133 |
| D7 retention (guardrail) | 11.8% | 12.2% | +0.4 pp | −2.0 to +2.7 pp | 0.749 |
| D14 retention (guardrail) | 8.1% | 6.7% | −1.4 pp | −3.3 to +0.4 pp | 0.134 |

- **SRM check:** 1,469 vs 1,472 (p = 0.956).
- **Decision: ITERATE.**
- **Next step:** re-test a stronger variant (an auto-started personalised quiz), sized at about 1,564 users per arm using the observed 44.7% baseline.

**Verification.** z-tests, CIs and power are checked against `statsmodels`. The Python sample size matches `statsmodels`' power solution to within one user. The browser calculator matches the Python results exactly over 150 parameter combinations, and its normal quantiles match `scipy` to 1e-8.

## Product recommendations

These are recommendations, not observed results. Reach comes from the simulated data. Impact, confidence and effort are stated assumptions (RICE).

| # | Experiment | Targets | Reach / quarter | RICE |
|---|---|---|---|---|
| 1 | Auto-start a 5-question personalised quiz after onboarding | signup → started a quiz (53.9%) | 2,960 signups | 1,480 |
| 2 | Day-1 "finish your next quiz" reminder | completed a quiz → completed a second quiz (69.9%) | 1,347 activated users | 1,077 |
| 3 | One-tap signup (Google / phone OTP) | install → signup (66.9%) | 4,422 installs | 737 |

**Channels (scenario, not a forecast):** moving 20% of the Instagram budget to YouTube adds about 28 activated users for the same assumed spend (1,700 → 1,728). That assumes no saturation, so validate it with a time-boxed budget test. Referral is the most efficient channel, but its volume comes from users inviting friends, so grow it through the invite flow rather than spend.

## Data provenance and limitations

- **Source:** `growthlens/generate.py`, numpy seed 42. Each user has their own random stream, so assigned users can be simulated under both arms to give the true effect.
- **Event schema:** `app_install`, `signup`, `experiment_assigned` (with `variant`), `onboarding_complete`, `app_open`, `quiz_start`, `quiz_complete` (with `attempt_id` and `score`).
- **Size:** 5,559 users, 60,942 raw events, 60,699 after de-duplication.
- **Deliberate data-quality noise:** 243 duplicated events (removed) and 40 quiz completions whose start event was lost (flagged).
- **Limitations:**
  - The behaviour comes from a model I wrote, so the patterns are plausible but not real.
  - Costs are assumptions.
  - D30-retained counts per channel are small (13–24 users), so cost per D30-retained user is indicative only.
  - There is no seasonality beyond weekends and one simulated campaign.
  - Everything is measured in one timezone.
- **No public dataset validation:** the analysis is not validated on a public event dataset.

## How it is built

```
growthlens/generate.py   simulated event log        -> data/users.csv, data/events.csv.gz, data/simulation_truth.json
sql/00_base.sql ...      DuckDB: de-duplication, ordered funnel, DAU/WAU/MAU, retention with eligibility,
sql/05_...sql            cohorts, growth accounting, segments, channels, experiment (CTEs, window functions)
growthlens/stats.py      SRM, z-test, CI, sample size, power, decision rule
growthlens/pipeline.py   runs SQL + stats        -> dashboard/data.js, data/processed/summary.json
dashboard/               static site: index.html, app.js, stats.js, styles.css, vendored Chart.js 4.4.1 (MIT)
```

| Layer | Technology |
|---|---|
| Data and SQL | Python, pandas, NumPy, DuckDB |
| Statistics | SciPy (tests verified against statsmodels) |
| Dashboard | HTML, CSS, JavaScript, Chart.js, GitHub Pages |
| Quality | pytest (71 tests incl. Playwright browser tests), Node test runner (6 tests), ruff, GitHub Actions |

## Reproduce

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
python -m growthlens.pipeline --regenerate   # rebuild the data and the dashboard payload (~10 s)
python -m http.server 8000                   # then open http://localhost:8000/dashboard/
```

To run the tests:

```bash
python -m playwright install chromium        # once, for the browser tests
python -m pytest
node --test "tests/js/*.test.mjs"
python scripts/screenshots.py http://127.0.0.1:8000   # optional: refresh the screenshots
```

Regenerating with seed 42 reproduces the committed CSV and JSON contents byte for byte. The test compares the decompressed event CSV because gzip encoding may differ across zlib versions. The dashboard also opens directly from `dashboard/index.html`, with no server needed.

## Deploy

GitHub Pages serves the repository root. `index.html` redirects to `dashboard/`. In the repository's **Settings → Pages**, choose *Deploy from a branch*, branch `main`, folder `/ (root)`. Nothing is built at deploy time, and the site needs no API keys or secrets.
