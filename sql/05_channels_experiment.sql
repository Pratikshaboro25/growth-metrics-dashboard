-- 05 · Channel comparison. Costs come from the channel_costs table (SIMULATED cost-per-install assumptions).
--   activation_rate   activated within 7 days / eligible installs (from funnel_users)
--   d7 / d30          day-N retention among installs eligible for that day
--   spend             installs x assumed CPI
--   cost per activated user = spend on eligible installs / activated users
--   cost per D30-retained user = spend on D30-eligible installs / D30-retained users
CREATE OR REPLACE TABLE channel_summary AS
WITH f AS (
    SELECT channel,
           COUNT(*) AS installs,
           COUNT(*) FILTER (WHERE eligible) AS eligible_installs,
           COUNT(*) FILTER (WHERE eligible AND t_first_complete IS NOT NULL) AS activated
    FROM funnel_users GROUP BY channel
), r AS (
    SELECT channel,
           COUNT(*) FILTER (WHERE day_n = 7 AND eligible) AS d7_eligible,
           COUNT(*) FILTER (WHERE day_n = 7 AND eligible AND retained) AS d7_retained,
           COUNT(*) FILTER (WHERE day_n = 30 AND eligible) AS d30_eligible,
           COUNT(*) FILTER (WHERE day_n = 30 AND eligible AND retained) AS d30_retained
    FROM retention_daily GROUP BY channel
)
SELECT f.channel, f.installs, c.cpi_inr,
       f.installs * c.cpi_inr AS spend_inr,
       f.eligible_installs, f.activated,
       f.activated * 1.0 / f.eligible_installs AS activation_rate,
       r.d7_retained * 1.0 / r.d7_eligible AS d7_retention,
       r.d30_retained * 1.0 / r.d30_eligible AS d30_retention,
       r.d30_retained AS d30_retained_users, r.d30_eligible,
       f.eligible_installs * c.cpi_inr / NULLIF(f.activated, 0) AS cost_per_activated_inr,
       r.d30_eligible * c.cpi_inr / NULLIF(r.d30_retained, 0) AS cost_per_d30_retained_inr
FROM f JOIN r USING (channel) JOIN channel_costs c USING (channel)
ORDER BY cost_per_activated_inr;

-- 06 · Experiment: intent-to-treat. Every assigned user is analysed in the arm they were assigned to,
-- whatever they did afterwards. No filtering on post-assignment behaviour.
CREATE OR REPLACE TABLE experiment_users AS
SELECT u.user_id, u.channel, u.variant, u.assign_ts,
       CAST(u.assign_ts AS DATE) AS assign_date,
       u.assign_ts <= p.obs_end - INTERVAL 168 HOUR AS eligible_primary,
       CAST(u.assign_ts AS DATE) + 14 <= p.last_date AS eligible_d14,
       EXISTS (SELECT 1 FROM events e WHERE e.user_id = u.user_id AND e.event_name = 'quiz_complete'
                 AND e.event_ts >= u.assign_ts AND e.event_ts <= u.assign_ts + INTERVAL 168 HOUR) AS activated_7d,
       EXISTS (SELECT 1 FROM user_day_activity a WHERE a.user_id = u.user_id
                 AND a.activity_date = CAST(u.assign_ts AS DATE) + 7) AS active_d7,
       EXISTS (SELECT 1 FROM user_day_activity a WHERE a.user_id = u.user_id
                 AND a.activity_date = CAST(u.assign_ts AS DATE) + 14) AS active_d14
FROM users u, params p
WHERE u.variant IS NOT NULL;

CREATE OR REPLACE TABLE experiment_summary AS
SELECT variant,
       COUNT(*) AS assigned,
       COUNT(*) FILTER (WHERE eligible_primary) AS n_primary,
       COUNT(*) FILTER (WHERE eligible_primary AND activated_7d) AS x_primary,
       COUNT(*) FILTER (WHERE eligible_primary) AS n_d7,
       COUNT(*) FILTER (WHERE eligible_primary AND active_d7) AS x_d7,
       COUNT(*) FILTER (WHERE eligible_d14) AS n_d14,
       COUNT(*) FILTER (WHERE eligible_d14 AND active_d14) AS x_d14
FROM experiment_users
GROUP BY variant
ORDER BY variant;
