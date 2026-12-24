-- 04 · Weekly growth accounting (Monday-start weeks, all 16 weeks fully observed).
--   new          active this week, and this is the user's first active week
--   retained     active this week and last week
--   resurrected  active this week, not last week, but active in some earlier week
--   churned      active last week, not this week (shown as a negative number)
--   inactive     installed by the end of the week but not active this week (the dormant pool)
--   quick ratio  (new + resurrected) / churned
CREATE OR REPLACE TABLE lifecycle_weekly AS
WITH uw AS (
    SELECT DISTINCT a.user_id, u.channel, CAST(date_trunc('week', a.activity_date) AS DATE) AS week
    FROM user_day_activity a JOIN users u USING (user_id)
), flagged AS (
    SELECT uw.*,
           MIN(week) OVER (PARTITION BY user_id) AS first_week,
           LAG(week) OVER (PARTITION BY user_id ORDER BY week) AS prev_active_week
    FROM uw
), weeks AS (
    SELECT DISTINCT CAST(date_trunc('week', d) AS DATE) AS week FROM date_spine
), dims AS (SELECT 'All' AS channel UNION ALL SELECT DISTINCT channel FROM users),
counts AS (
    SELECT w.week, dims.channel,
           COUNT(*) FILTER (WHERE f.week = w.week AND f.first_week = w.week) AS new_users,
           COUNT(*) FILTER (WHERE f.week = w.week AND f.prev_active_week = w.week - 7) AS retained_users,
           COUNT(*) FILTER (WHERE f.week = w.week AND f.first_week < w.week AND f.prev_active_week < w.week - 7) AS resurrected_users
    FROM weeks w CROSS JOIN dims
    LEFT JOIN flagged f ON f.week = w.week AND (dims.channel = 'All' OR f.channel = dims.channel)
    GROUP BY w.week, dims.channel
), churn AS (
    SELECT w.week, dims.channel,
           COUNT(*) FILTER (WHERE f.week = w.week - 7 AND NOT EXISTS (
               SELECT 1 FROM uw x WHERE x.user_id = f.user_id AND x.week = w.week)) AS churned_users
    FROM weeks w CROSS JOIN dims
    LEFT JOIN flagged f ON f.week = w.week - 7 AND (dims.channel = 'All' OR f.channel = dims.channel)
    GROUP BY w.week, dims.channel
), installed AS (
    SELECT w.week, dims.channel, COUNT(u.user_id) AS installed_to_date
    FROM weeks w CROSS JOIN dims
    LEFT JOIN users u ON u.install_date <= w.week + 6 AND (dims.channel = 'All' OR u.channel = dims.channel)
    GROUP BY w.week, dims.channel
)
SELECT c.week, c.channel, c.new_users, c.retained_users, c.resurrected_users, ch.churned_users,
       c.new_users + c.retained_users + c.resurrected_users AS active_users,
       i.installed_to_date - (c.new_users + c.retained_users + c.resurrected_users) AS inactive_users,
       (c.new_users + c.resurrected_users) * 1.0 / NULLIF(ch.churned_users, 0) AS quick_ratio
FROM counts c JOIN churn ch USING (week, channel) JOIN installed i USING (week, channel)
ORDER BY c.channel, c.week;

-- Engagement segments: behaviour in the last 28 observed days, for users installed at least 28 days before
-- the end of the window who were ever active. Rules are fixed thresholds on active days, not a model.
CREATE OR REPLACE TABLE engagement_segments AS
WITH pop AS (
    SELECT u.user_id, u.channel
    FROM users u, params p
    WHERE u.install_date <= p.last_date - 27
      AND EXISTS (SELECT 1 FROM user_day_activity a WHERE a.user_id = u.user_id)
), last28 AS (
    SELECT pop.user_id, pop.channel,
           COUNT(a.activity_date) AS active_days_28,
           (SELECT COUNT(*) FROM events e, params p2 WHERE e.user_id = pop.user_id AND e.event_name = 'quiz_complete'
              AND CAST(e.event_ts AS DATE) > p2.last_date - 28) AS quizzes_28
    FROM pop
    LEFT JOIN user_day_activity a ON a.user_id = pop.user_id
          AND a.activity_date > (SELECT last_date FROM params) - 28
    GROUP BY pop.user_id, pop.channel
)
SELECT *,
       CASE WHEN active_days_28 >= 10 THEN 'Power'
            WHEN active_days_28 >= 4 THEN 'Core'
            WHEN active_days_28 >= 1 THEN 'Casual'
            ELSE 'Dormant' END AS segment
FROM last28;
