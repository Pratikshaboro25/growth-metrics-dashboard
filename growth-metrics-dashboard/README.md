# 📊 Growth Metrics Dashboard

A product analytics project for **QuizLoop**, a fictional exam-prep quiz app. It answers the questions a PM asks every week:

- **Activation:** where in onboarding do users drop off?
- **Retention:** do users come back in week 1, week 4, week 8?
- **Channels:** which acquisition channel brings users who *stick*, not just users who install?
- **Experiments:** did a personalised first quiz actually raise activation?

> ⚠️ **The data is simulated.** QuizLoop isn't a real app. `data/generate_data.py` creates a realistic event log (5,657 users, 12 weeks) so the full pipeline can be built and shown end to end.

**Live dashboard:** https://pratikshaboro25.github.io/growth-metrics-dashboard/

![Dashboard](screenshot.png)

## Results (on the simulated data)

| Metric | Value |
| :-- | --: |
| Activation rate (finished a first quiz) | 20.8% |
| Week-1 retention | 28.7% |
| Week-4 retention | 8.6% |
| A/B test: personalised first quiz | **+5.9 pts** activation (17.9% → 23.7%), p < 0.001 |
| Best channel | Friend referral: 42.1% activation vs 12.1% for Instagram ads |

## How it works

```
data/generate_data.py   →  data/users.csv, data/events.csv   (simulated event log)
analysis/metrics.py     →  dashboard/data.json + data.js     (funnel, cohorts, channels, A/B test)
dashboard/index.html    →  the dashboard (HTML + Chart.js)
```

**Metric definitions**
- **Activated:** a user who finished at least one full quiz. That's the "aha" moment, when the user first gets a score and sees what to study.
- **Week-N retention:** the share of a signup cohort who took a quiz N weeks after signing up.
- **A/B test:** a two-proportion z-test on activation rate, with a 95% confidence interval for the lift.

## Run it yourself

```bash
pip install -r requirements.txt
python data/generate_data.py
python analysis/metrics.py
open dashboard/index.html      # or double-click it
```

## What I learned

- **Pick one activation event** and define it before looking at the data. Otherwise every chart tells a different story.
- **Install counts lie.** Instagram ads brought the most users but the worst activation. Referrals brought the fewest but the best.
- **A lift isn't real until you check it.** The z-test and confidence interval show whether +5.9 points is signal or noise.

---
Built by [Pratiksha Boro](https://github.com/Pratikshaboro25) · Python, pandas, Chart.js
