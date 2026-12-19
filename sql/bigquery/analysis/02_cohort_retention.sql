-- GrowthIQ analysis 02 | Weekly acquisition cohorts and retention (any session = active)
-- Business question: of the users first seen in week W, what share come back in week W+1, W+2, ...?
-- Flags: is_partial_cohort (week of 2020-10-26 contains only Sunday 2020-11-01),
--        only observable cells are produced (GENERATE_ARRAY up to the last full week): unobserved cells are
--        right-censored, so they are left out instead of being shown as 0% retention.
WITH a AS (
  SELECT DISTINCT
    s.user_key,
    u.cohort_week,
    DATE_DIFF(DATE_TRUNC(PARSE_DATE('%Y%m%d', CAST(s.date_key AS STRING)), WEEK(MONDAY)),
              u.cohort_week, WEEK(MONDAY))                                    AS week_offset
  FROM `growthiq-518204.growthiq_ga4.fct_sessions` s
  JOIN `growthiq-518204.growthiq_ga4.dim_user`     u USING (user_key)
), c AS (
  SELECT cohort_week, week_offset, COUNT(*) AS active_users
  FROM a GROUP BY cohort_week, week_offset
), grid AS (                                   -- every (cohort, offset) cell that is observable, even if 0 users
  SELECT cw.cohort_week, off AS week_offset
  FROM (SELECT DISTINCT cohort_week FROM c) cw,
       UNNEST(GENERATE_ARRAY(0, DATE_DIFF(DATE '2021-01-25', cw.cohort_week, WEEK(MONDAY)))) AS off
)
SELECT
  g.cohort_week,
  g.week_offset,
  DATE_ADD(g.cohort_week, INTERVAL g.week_offset WEEK)                         AS activity_week,
  IFNULL(c.active_users, 0)                                                    AS active_users,
  MAX(IF(g.week_offset = 0, c.active_users, NULL)) OVER (PARTITION BY g.cohort_week) AS cohort_size,
  ROUND(IFNULL(c.active_users, 0)
        / MAX(IF(g.week_offset = 0, c.active_users, NULL)) OVER (PARTITION BY g.cohort_week), 4) AS retention,
  g.cohort_week = DATE '2020-10-26'                                            AS is_partial_cohort
FROM grid g
LEFT JOIN c USING (cohort_week, week_offset)
ORDER BY g.cohort_week, g.week_offset;
