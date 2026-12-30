-- name: calls at one lot
SELECT count(*) FROM calls WHERE bbl = (SELECT bbl FROM calls WHERE bbl <> '' ORDER BY unique_key LIMIT 1);
-- name: open police calls
SELECT unique_key, created_date FROM calls WHERE agency = 'NYPD' AND status <> 'Closed' ORDER BY created_date LIMIT 20;
-- name: calls in the last day
SELECT count(*) FROM calls WHERE created_date > (SELECT datetime(max(created_date), '-1 day') FROM calls);
-- name: page 200 of the newest
SELECT unique_key, created_date FROM calls ORDER BY created_date DESC LIMIT 50 OFFSET 10000;
-- name: page 200 by borough
SELECT unique_key, borough FROM calls ORDER BY borough, complaint_type LIMIT 50 OFFSET 10000;
-- name: top 10 complaints per borough
SELECT borough, complaint_type, n FROM (SELECT borough, complaint_type, count(*) AS n, rank() OVER (PARTITION BY borough ORDER BY count(*) DESC) AS r FROM calls GROUP BY borough, complaint_type) WHERE r <= 10;
-- name: calls per day
SELECT substr(created_date, 1, 10) AS day, count(*) FROM calls GROUP BY day;
-- name: average hours to close
SELECT agency, avg((julianday(closed_date) - julianday(created_date)) * 24) FROM calls WHERE closed_date <> '' GROUP BY agency;
-- name: all heat calls in order
SELECT unique_key FROM calls WHERE complaint_type LIKE 'HEAT%' ORDER BY incident_zip, created_date;
-- name: lots with over 20 calls
SELECT bbl, count(*) AS n FROM calls WHERE bbl <> '' GROUP BY bbl HAVING n > 20 ORDER BY n DESC;
-- name: calls within 200 metres of the latest 20
SELECT a.unique_key, count(*) FROM (SELECT * FROM calls WHERE latitude IS NOT NULL ORDER BY created_date DESC LIMIT 20) a JOIN calls b ON abs(a.latitude - b.latitude) < 0.0018 AND abs(a.longitude - b.longitude) < 0.0024 GROUP BY a.unique_key;
-- name: calls above the average for their lot
SELECT count(*) FROM calls a WHERE julianday(a.closed_date) - julianday(a.created_date) > (SELECT avg(julianday(b.closed_date) - julianday(b.created_date)) FROM calls b WHERE b.bbl = a.bbl);
-- name: pairs in one zip within an hour
SELECT count(*) FROM calls a JOIN calls b ON b.created_date BETWEEN a.created_date AND datetime(a.created_date, '+1 hour') AND a.incident_zip = b.incident_zip AND a.complaint_type = b.complaint_type AND a.unique_key < b.unique_key;
-- name: complaints never seen in the first month
SELECT DISTINCT complaint_type FROM calls WHERE complaint_type NOT IN (SELECT complaint_type FROM calls WHERE created_date < '2020-02-01');
