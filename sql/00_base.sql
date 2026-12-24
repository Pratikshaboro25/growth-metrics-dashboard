-- 00 · Clean base tables. Inputs (registered by growthlens/pipeline.py): raw_events, raw_users, params.
--   params(start_date DATE, last_date DATE, obs_end TIMESTAMP)  -- observation window, inclusive

-- Duplicated rows (client retries) are identical on every column except event_id: keep the first.
CREATE OR REPLACE TABLE events AS
SELECT * EXCLUDE (rn)
FROM (
    SELECT *,
           ROW_NUMBER() OVER (
               PARTITION BY user_id, event_ts, event_name, attempt_id, variant, score
               ORDER BY event_id
           ) AS rn
    FROM raw_events
)
WHERE rn = 1;

CREATE OR REPLACE TABLE data_quality AS
SELECT 'raw_rows' AS check_name, (SELECT COUNT(*) FROM raw_events) AS value
UNION ALL SELECT 'duplicate_rows_removed', (SELECT COUNT(*) FROM raw_events) - (SELECT COUNT(*) FROM events)
UNION ALL SELECT 'completes_without_start',
       (SELECT COUNT(*) FROM events c
        WHERE c.event_name = 'quiz_complete'
          AND NOT EXISTS (SELECT 1 FROM events s WHERE s.event_name = 'quiz_start' AND s.attempt_id = c.attempt_id))
UNION ALL SELECT 'events_after_obs_end', (SELECT COUNT(*) FROM events, params WHERE event_ts > obs_end);

-- One row per user: install, channel, first signup, experiment assignment.
CREATE OR REPLACE TABLE users AS
SELECT u.user_id,
       u.install_ts,
       CAST(u.install_ts AS DATE) AS install_date,
       u.channel,
       s.signup_ts,
       a.variant,
       a.assign_ts
FROM raw_users u
LEFT JOIN (SELECT user_id, MIN(event_ts) AS signup_ts FROM events WHERE event_name = 'signup' GROUP BY user_id) s
       USING (user_id)
LEFT JOIN (SELECT user_id, ANY_VALUE(variant) AS variant, MIN(event_ts) AS assign_ts
           FROM events WHERE event_name = 'experiment_assigned' GROUP BY user_id) a
       USING (user_id);

-- Activity definition: a user is ACTIVE on a date if they started at least one quiz that day.
-- (app_open alone does not count: opening the app is not the product's core action.)
CREATE OR REPLACE TABLE user_day_activity AS
SELECT DISTINCT user_id, CAST(event_ts AS DATE) AS activity_date
FROM events
WHERE event_name = 'quiz_start';

CREATE OR REPLACE TABLE date_spine AS
SELECT CAST(d AS DATE) AS d
FROM params, generate_series(params.start_date, params.last_date, INTERVAL 1 DAY) AS t(d);
