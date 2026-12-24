-- 03 · Retention. Cohort = install date. Base = every install (top of funnel).
-- Day-N retention: share of ELIGIBLE users active on calendar day install_date + N.
--   Eligible for day N only if install_date + N <= last_date (that day is fully observed).
--   A user who has not yet reached day N is excluded from the denominator, never counted as "not retained".
-- Week-k retention: active on any day in [7k, 7k + 6] after install; eligible if install_date + 7k + 6 <= last_date.
CREATE OR REPLACE TABLE retention_daily AS
WITH n AS (SELECT range AS day_n FROM range(0, 91)),
ud AS (
    SELECT u.user_id, u.channel, u.install_date, n.day_n,
           u.install_date + CAST(n.day_n AS INT) <= p.last_date AS eligible
    FROM users u CROSS JOIN n CROSS JOIN params p
)
SELECT ud.*, (a.user_id IS NOT NULL) AS retained
FROM ud
LEFT JOIN user_day_activity a
       ON a.user_id = ud.user_id AND a.activity_date = ud.install_date + CAST(ud.day_n AS INT);

CREATE OR REPLACE TABLE retention_curve AS
SELECT c.channel, r.day_n,
       COUNT(*) FILTER (WHERE r.eligible) AS eligible_users,
       COUNT(*) FILTER (WHERE r.eligible AND r.retained) AS retained_users,
       COUNT(*) FILTER (WHERE r.eligible AND r.retained) * 1.0 / NULLIF(COUNT(*) FILTER (WHERE r.eligible), 0) AS retention
FROM retention_daily r
CROSS JOIN (SELECT 'All' AS channel UNION ALL SELECT DISTINCT channel FROM users) c
WHERE c.channel = 'All' OR r.channel = c.channel
GROUP BY c.channel, r.day_n
ORDER BY c.channel, r.day_n;

-- Weekly install cohorts (Monday-start). A cell is reported only when EVERY user in the cohort is eligible.
CREATE OR REPLACE TABLE cohort_weekly AS
WITH k AS (SELECT range AS week_k FROM range(0, 16)),
uw AS (
    SELECT u.user_id, u.channel, CAST(date_trunc('week', u.install_date) AS DATE) AS cohort_week,
           u.install_date, k.week_k,
           u.install_date + CAST(7 * k.week_k + 6 AS INT) <= p.last_date AS eligible
    FROM users u CROSS JOIN k CROSS JOIN params p
), act AS (
    SELECT uw.*, EXISTS (
        SELECT 1 FROM user_day_activity a
        WHERE a.user_id = uw.user_id
          AND a.activity_date BETWEEN uw.install_date + CAST(7 * uw.week_k AS INT)
                                  AND uw.install_date + CAST(7 * uw.week_k + 6 AS INT)) AS retained
    FROM uw
)
SELECT c.channel, a.cohort_week, a.week_k,
       COUNT(*) AS cohort_size,
       COUNT(*) FILTER (WHERE a.eligible) AS eligible_users,
       COUNT(*) FILTER (WHERE a.eligible AND a.retained) AS retained_users,
       CASE WHEN COUNT(*) FILTER (WHERE a.eligible) = COUNT(*)
            THEN COUNT(*) FILTER (WHERE a.retained) * 1.0 / COUNT(*) END AS retention
FROM act a
CROSS JOIN (SELECT 'All' AS channel UNION ALL SELECT DISTINCT channel FROM users) c
WHERE c.channel = 'All' OR a.channel = c.channel
GROUP BY c.channel, a.cohort_week, a.week_k
ORDER BY c.channel, a.cohort_week, a.week_k;
