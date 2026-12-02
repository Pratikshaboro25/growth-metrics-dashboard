"""
Generate a SIMULATED event log for QuizLoop, a fictional exam-prep quiz app.

Nothing here is real user data. The numbers are made up but follow realistic patterns,
so the analysis and dashboard can be built and explained end to end.

Output: data/users.csv and data/events.csv
"""
import csv
import random
from datetime import date, timedelta
from pathlib import Path

random.seed(42)  # same data every run

START = date(2026, 6, 1)
WEEKS = 12
OUT = Path(__file__).parent

# Where users come from, with how many sign up and how "good" each channel is
CHANNELS = {
    "Instagram ads":    {"share": 0.35, "quality": 0.85},
    "Google search":    {"share": 0.25, "quality": 1.10},
    "YouTube":          {"share": 0.25, "quality": 1.00},
    "Friend referral":  {"share": 0.15, "quality": 1.30},
}

# Base chance of reaching each step, given the previous one
FUNNEL = {
    "signed_up": 0.62,        # installed -> created an account
    "started_quiz": 0.55,     # signed up -> started a quiz
    "finished_quiz": 0.48,    # started -> finished a full quiz (= activated)
}

# A/B test: variant B gets a personalised first quiz based on the exam they picked
AB_LIFT_ON_REVIEW = 1.18


def pick_channel():
    r, total = random.random(), 0
    for name, c in CHANNELS.items():
        total += c["share"]
        if r <= total:
            return name
    return name


def main():
    users, events = [], []
    uid = 0
    for week in range(WEEKS):
        signups = int(260 + week * 38 + random.gauss(0, 25))  # steady growth
        for _ in range(signups):
            uid += 1
            channel = pick_channel()
            q = CHANNELS[channel]["quality"]
            variant = random.choice(["A", "B"])
            signup = START + timedelta(days=week * 7 + random.randint(0, 6))
            users.append([uid, signup.isoformat(), channel, variant])
            events.append([uid, signup.isoformat(), "install"])

            # Walk the funnel
            day = signup
            activated = True
            for step, p in FUNNEL.items():
                p = min(0.95, p * q * (AB_LIFT_ON_REVIEW if step == "finished_quiz" and variant == "B" else 1))
                if random.random() < p:
                    day = day + timedelta(days=random.choice([0, 0, 0, 1, 2]))
                    events.append([uid, day.isoformat(), step])
                else:
                    activated = False
                    break

            # Returning visits over the next weeks (activated users return much more)
            stay = (0.62 if activated else 0.18) * q
            for w in range(1, 9):
                if random.random() < stay:
                    d = signup + timedelta(days=w * 7 + random.randint(0, 6))
                    events.append([uid, d.isoformat(), "quiz_session"])
                    stay *= 0.9
                else:
                    stay *= 0.55

    with open(OUT / "users.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["user_id", "signup_date", "channel", "ab_variant"])
        w.writerows(users)
    with open(OUT / "events.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["user_id", "event_date", "event"])
        w.writerows(events)
    print(f"Wrote {len(users):,} users and {len(events):,} events (simulated)")


if __name__ == "__main__":
    main()
