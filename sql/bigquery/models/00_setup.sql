-- GrowthIQ star schema | 00 setup: dataset + reusable UDFs
-- Dataset lives in the user's BigQuery Sandbox project (tables expire after 60 days in Sandbox; re-run to rebuild).

CREATE SCHEMA IF NOT EXISTS `growthiq-518204.growthiq_ga4` OPTIONS (location = 'US');

-- Placeholder values produced by GA4 obfuscation -> 'unknown'. NOTE: '(direct)' and '(none)' are REAL values (direct traffic) and are kept.
CREATE OR REPLACE FUNCTION `growthiq-518204.growthiq_ga4.clean_label`(x STRING) AS (
  IF(x IS NULL OR TRIM(x) = '' OR x IN ('<Other>', '(data deleted)', '(not set)'), 'unknown', x)
);

-- Channel grouping (simplified GA4 default channel group + data-quality buckets). Medium is checked before source,
-- so a known medium with an obfuscated source (e.g. <Other> / organic) still lands in its real channel.
CREATE OR REPLACE FUNCTION `growthiq-518204.growthiq_ga4.channel_group`(src STRING, med STRING) AS (
  CASE
    WHEN (src IS NULL OR src = '') AND (med IS NULL OR med = '')               THEN 'Not recorded'
    WHEN src = '(direct)'                                                      THEN 'Direct'
    WHEN med = 'referral' AND REGEXP_CONTAINS(src, r'googlemerchandisestore\.com') THEN 'Self-referral'
    WHEN med = 'organic'                                                       THEN 'Organic Search'
    WHEN med IN ('cpc', 'ppc', 'paidsearch')                                   THEN 'Paid Search'
    WHEN med = 'referral'                                                      THEN 'Referral'
    WHEN med = 'affiliate'                                                     THEN 'Affiliates'
    WHEN med = 'email'                                                         THEN 'Email'
    WHEN med IN ('<Other>', '(data deleted)') OR med IS NULL OR med = ''       THEN 'Obfuscated'
    ELSE 'Other'
  END
);
