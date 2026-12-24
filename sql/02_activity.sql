-- 02 · DAU / WAU / MAU, new vs returning, stickiness. Computed for all users and per channel.
--   DAU(d) = users active on d.  WAU(d) = users active in [d-6, d].  MAU(d) = users active in [d-27, d].
--   New on d = active on d and installed on d.  Returning on d = active on d and installed before d.
--   WAU/MAU are reported only once the trailing window lies fully inside the data.
CREATE OR REPLACE TABLE activity_daily AS
WITH act AS (
    SELECT a.user_id, a.activity_date, u.channel, u.install_date
    FROM user_day_activity a JOIN users u USING (user_id)
), dims AS (
    SELECT 'All' AS channel UNION ALL SELECT DISTINCT channel FROM users
), grid AS (
    SELECT s.d, dims.channel FROM date_spine s CROSS JOIN dims
)
SELECT g.d AS date, g.channel,
       COUNT(DISTINCT a.user_id) FILTER (WHERE a.activity_date = g.d) AS dau,
       COUNT(DISTINCT a.user_id) FILTER (WHERE a.activity_date = g.d AND a.install_date = g.d) AS dau_new,
       COUNT(DISTINCT a.user_id) FILTER (WHERE a.activity_date = g.d AND a.install_date < g.d) AS dau_returning,
       CASE WHEN g.d >= (SELECT start_date FROM params) + 6
            THEN COUNT(DISTINCT a.user_id) FILTER (WHERE a.activity_date BETWEEN g.d - 6 AND g.d) END AS wau,
       CASE WHEN g.d >= (SELECT start_date FROM params) + 27
            THEN COUNT(DISTINCT a.user_id) FILTER (WHERE a.activity_date BETWEEN g.d - 27 AND g.d) END AS mau
FROM grid g
LEFT JOIN act a ON (g.channel = 'All' OR a.channel = g.channel)
              AND a.activity_date BETWEEN g.d - 27 AND g.d
GROUP BY g.d, g.channel
ORDER BY g.channel, g.d;

-- Installs per day (for the overview), with a 7-day rolling mean via a window function.
CREATE OR REPLACE TABLE installs_daily AS
WITH x AS (
    SELECT s.d AS date, c.channel,
           COUNT(u.user_id) AS installs
    FROM date_spine s
    CROSS JOIN (SELECT 'All' AS channel UNION ALL SELECT DISTINCT channel FROM users) c
    LEFT JOIN users u ON u.install_date = s.d AND (c.channel = 'All' OR u.channel = c.channel)
    GROUP BY s.d, c.channel
)
SELECT *, AVG(installs) OVER (PARTITION BY channel ORDER BY date ROWS BETWEEN 6 PRECEDING AND CURRENT ROW) AS installs_7d_avg
FROM x ORDER BY channel, date;

-- Weekly engagement: quiz completion rate and completed quizzes per weekly active user.
-- Completion rate = attempts completed / attempts started (attempt-level), for attempts started in the week.
-- Attempts started in the final 2 hours of the window are excluded (their completion may not be observed).
CREATE OR REPLACE TABLE engagement_weekly AS
WITH attempts AS (
    SELECT s.user_id, s.attempt_id, s.event_ts AS start_ts,
           EXISTS (SELECT 1 FROM events c WHERE c.event_name = 'quiz_complete' AND c.attempt_id = s.attempt_id) AS completed
    FROM events s, params p
    WHERE s.event_name = 'quiz_start' AND s.event_ts <= p.obs_end - INTERVAL 2 HOUR
), aw AS (
    SELECT date_trunc('week', a.start_ts) AS week, ch.channel,
           COUNT(*) AS attempts, SUM(CAST(a.completed AS INT)) AS completed,
           COUNT(DISTINCT a.user_id) AS weekly_active
    FROM attempts a JOIN users u USING (user_id)
    CROSS JOIN (SELECT 'All' AS channel UNION ALL SELECT DISTINCT channel FROM users) ch
    WHERE ch.channel = 'All' OR u.channel = ch.channel
    GROUP BY 1, 2
)
SELECT CAST(week AS DATE) AS week, channel, attempts, completed, weekly_active,
       completed * 1.0 / attempts AS completion_rate,
       completed * 1.0 / weekly_active AS quizzes_per_active_user
FROM aw ORDER BY channel, week;
