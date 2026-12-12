WITH s AS (
  SELECT fullVisitorId AS u, visitStartTime AS t, channelGrouping AS ch, device.deviceCategory AS dev,
    IFNULL(totals.transactions, 0) AS tx, IFNULL(totals.transactionRevenue, 0) / 1e6 AS rev
  FROM `bigquery-public-data.google_analytics_sample.ga_sessions_*`
),
f AS (
  SELECT u, MIN(t) AS t0, ARRAY_AGG(ch ORDER BY t LIMIT 1)[OFFSET(0)] AS ch0, ARRAY_AGG(dev ORDER BY t LIMIT 1)[OFFSET(0)] AS dev0
  FROM s GROUP BY u
),
c AS (
  SELECT f.u, f.ch0, f.dev0,
    SUM(IF(s.t - f.t0 < 30 * 86400, s.rev, 0)) AS r30, SUM(IF(s.t - f.t0 < 90 * 86400, s.rev, 0)) AS r90,
    SUM(IF(s.t - f.t0 < 180 * 86400, s.rev, 0)) AS r180, SUM(IF(s.t - f.t0 < 180 * 86400, s.tx, 0)) AS tx180,
    COUNTIF(s.t - f.t0 < 180 * 86400 AND s.tx > 0) AS buy_sessions180
  FROM f JOIN s USING (u)
  WHERE f.t0 < UNIX_SECONDS(TIMESTAMP '2017-02-01')
  GROUP BY f.u, f.ch0, f.dev0
)
SELECT
  (SELECT TO_JSON_STRING(ARRAY_AGG(STRUCT(ch0, users, buyers, repeat_buyers, r30, r90, r180, tx180) ORDER BY users DESC)) FROM (
     SELECT ch0, COUNT(*) AS users, COUNTIF(r180 > 0) AS buyers, COUNTIF(buy_sessions180 >= 2) AS repeat_buyers,
       ROUND(SUM(r30), 2) AS r30, ROUND(SUM(r90), 2) AS r90, ROUND(SUM(r180), 2) AS r180, SUM(tx180) AS tx180
     FROM c GROUP BY ch0)) AS ltv_by_channel,
  (SELECT TO_JSON_STRING(ARRAY_AGG(STRUCT(ch0, dev0, users, buyers, r180) ORDER BY users DESC)) FROM (
     SELECT ch0, dev0, COUNT(*) AS users, COUNTIF(r180 > 0) AS buyers, ROUND(SUM(r180), 2) AS r180
     FROM c GROUP BY ch0, dev0 HAVING COUNT(*) >= 500)) AS ltv_by_channel_device,
  (SELECT TO_JSON_STRING(STRUCT(COUNT(*) AS users, COUNTIF(r180 > 0) AS buyers, ROUND(SUM(r180), 2) AS r180,
     APPROX_QUANTILES(IF(r180 > 0, r180, NULL), 10) AS buyer_rev_deciles)) FROM c) AS cohort_summary
