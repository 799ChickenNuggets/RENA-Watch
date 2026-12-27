-- The production tables use different release keys and retain competing versions.
WITH ranked AS (
  SELECT a.*, row_number() OVER (PARTITION BY record_key ORDER BY revision DESC) AS which
  FROM acts a
)
SELECT a.record_key, a.event, a.day, a.award, p.since, p.provisional
FROM ranked a LEFT JOIN periods p
  ON a.firm = p.firm AND a.day BETWEEN p.since AND p.through
WHERE a.which = 1
ORDER BY CAST(a.record_key AS INTEGER), p.since
