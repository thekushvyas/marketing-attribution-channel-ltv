-- Google Merchandise Store GA360 sample (Aug 1 2016 - Aug 1 2017): user journeys for attribution.
-- Journey = a user's sessions in time order, up to and including the first session with a transaction.
WITH s AS (
  SELECT fullVisitorId AS u, visitStartTime AS t, channelGrouping AS ch,
    IFNULL(totals.transactions, 0) > 0 AS conv, IFNULL(totals.transactionRevenue, 0) / 1e6 AS rev
  FROM `bigquery-public-data.google_analytics_sample.ga_sessions_*`
),
o AS (
  SELECT *, ROW_NUMBER() OVER (PARTITION BY u ORDER BY t) AS k,
    MIN(IF(conv, t, NULL)) OVER (PARTITION BY u) AS first_conv_t
  FROM s
),
j AS (SELECT * FROM o WHERE first_conv_t IS NULL OR t <= first_conv_t),
p AS (
  SELECT u, ARRAY_AGG(ch ORDER BY t) AS path, LOGICAL_OR(conv) AS converted, SUM(IF(conv, rev, 0)) AS rev
  FROM j GROUP BY u
),
tr AS (
  SELECT a, b, COUNT(*) AS n FROM (
    SELECT IF(i = 0, '(start)', path[OFFSET(i - 1)]) AS a,
      IF(i = ARRAY_LENGTH(path), IF(converted, '(conversion)', '(null)'), path[OFFSET(i)]) AS b
    FROM p, UNNEST(GENERATE_ARRAY(0, ARRAY_LENGTH(path))) AS i)
  GROUP BY a, b
),
co AS (
  SELECT ARRAY_TO_STRING(ARRAY(SELECT DISTINCT x FROM UNNEST(path) AS x ORDER BY x), '|') AS cset,
    COUNT(*) AS journeys, COUNTIF(converted) AS conv, ROUND(SUM(rev), 2) AS rev
  FROM p GROUP BY cset
),
lt AS (
  SELECT path[OFFSET(ARRAY_LENGTH(path) - 1)] AS ch_last, path[OFFSET(0)] AS ch_first, ARRAY_LENGTH(path) AS len, converted, rev FROM p
)
SELECT
  (SELECT TO_JSON_STRING(ARRAY_AGG(STRUCT(a, b, n))) FROM tr) AS transitions,
  (SELECT TO_JSON_STRING(ARRAY_AGG(STRUCT(cset, journeys, conv, rev) ORDER BY journeys DESC)) FROM co) AS coalitions,
  (SELECT TO_JSON_STRING(ARRAY_AGG(STRUCT(ch, last_conv, last_rev, first_conv, first_rev))) FROM (
     SELECT ch, SUM(lc) AS last_conv, ROUND(SUM(lr), 2) AS last_rev, SUM(fc) AS first_conv, ROUND(SUM(fr), 2) AS first_rev FROM (
       SELECT ch_last AS ch, COUNTIF(converted) AS lc, SUM(IF(converted, rev, 0)) AS lr, 0 AS fc, 0.0 AS fr FROM lt GROUP BY ch_last
       UNION ALL
       SELECT ch_first, 0, 0.0, COUNTIF(converted), SUM(IF(converted, rev, 0)) FROM lt GROUP BY ch_first)
     GROUP BY ch)) AS single_touch,
  (SELECT TO_JSON_STRING(ARRAY_AGG(STRUCT(l, users, conv) ORDER BY l)) FROM (
     SELECT LEAST(len, 8) AS l, COUNT(*) AS users, COUNTIF(converted) AS conv FROM lt GROUP BY l)) AS lengths
