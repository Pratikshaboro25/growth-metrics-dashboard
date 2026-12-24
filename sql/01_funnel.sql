-- 01 · Ordered activation funnel, per user.
-- Stages must happen in order, each at or after the previous stage, and within 168 h (7 days) of install:
--   install -> signup -> first quiz started -> first quiz completed -> second quiz completed
-- Activated = reached "first quiz completed".
-- Eligible installs: install_ts <= obs_end - 168 h, so every eligible user had the full 7 days to convert.
CREATE OR REPLACE TABLE funnel_users AS
WITH base AS (
    SELECT u.user_id, u.channel, u.install_ts,
           u.install_ts + INTERVAL 168 HOUR AS deadline,
           u.install_ts <= p.obs_end - INTERVAL 168 HOUR AS eligible
    FROM users u, params p
), s1 AS (   -- signup
    SELECT b.*, (SELECT MIN(e.event_ts) FROM events e
                 WHERE e.user_id = b.user_id AND e.event_name = 'signup'
                   AND e.event_ts >= b.install_ts AND e.event_ts <= b.deadline) AS t_signup
    FROM base b
), s2 AS (   -- first quiz started after signup
    SELECT s1.*, (SELECT MIN(e.event_ts) FROM events e
                  WHERE e.user_id = s1.user_id AND e.event_name = 'quiz_start'
                    AND e.event_ts >= s1.t_signup AND e.event_ts <= s1.deadline) AS t_first_start
    FROM s1
), completes AS (  -- completions after the first start, numbered in time order
    SELECT s2.user_id, e.event_ts,
           ROW_NUMBER() OVER (PARTITION BY s2.user_id ORDER BY e.event_ts, e.attempt_id) AS n
    FROM s2
    JOIN events e ON e.user_id = s2.user_id AND e.event_name = 'quiz_complete'
                 AND e.event_ts >= s2.t_first_start AND e.event_ts <= s2.deadline
)
SELECT s2.user_id, s2.channel, s2.install_ts, s2.eligible,
       s2.t_signup, s2.t_first_start,
       c1.event_ts AS t_first_complete,
       c2.event_ts AS t_second_complete
FROM s2
LEFT JOIN completes c1 ON c1.user_id = s2.user_id AND c1.n = 1
LEFT JOIN completes c2 ON c2.user_id = s2.user_id AND c2.n = 2;

-- Onboarding is tracked separately: users can skip it and still take a quiz.
CREATE OR REPLACE TABLE onboarding AS
SELECT u.user_id, u.channel,
       EXISTS (SELECT 1 FROM events e WHERE e.user_id = u.user_id AND e.event_name = 'onboarding_complete'
                 AND e.event_ts >= u.signup_ts AND e.event_ts <= u.signup_ts + INTERVAL 24 HOUR) AS onboarded_24h
FROM users u, params p
WHERE u.signup_ts IS NOT NULL AND u.signup_ts <= p.obs_end - INTERVAL 24 HOUR;
