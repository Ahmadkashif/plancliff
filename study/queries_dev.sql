-- name: one call by key
SELECT * FROM calls WHERE unique_key = (SELECT min(unique_key) FROM calls);
-- name: calls per agency
SELECT agency, count(*) FROM calls GROUP BY agency;
-- name: latest 50 calls
SELECT unique_key, created_date, complaint_type FROM calls ORDER BY created_date DESC LIMIT 50;
-- name: last 50 closed
SELECT unique_key, closed_date FROM calls ORDER BY closed_date DESC LIMIT 50;
-- name: search the text
SELECT count(*) FROM calls WHERE descriptor LIKE '%loud%';
-- name: how many lots
SELECT count(DISTINCT bbl) FROM calls;
-- name: repeat calls at one lot
SELECT count(*) FROM calls a JOIN calls b ON a.bbl = b.bbl AND a.complaint_type = b.complaint_type AND b.unique_key > a.unique_key;
-- name: similar calls for the latest 100
SELECT a.unique_key, (SELECT count(*) FROM calls b WHERE b.descriptor = a.descriptor AND b.incident_zip = a.incident_zip) FROM (SELECT * FROM calls ORDER BY created_date DESC LIMIT 100) a;
-- name: newest call in each zip
SELECT incident_zip, unique_key FROM (SELECT incident_zip, unique_key, row_number() OVER (PARTITION BY incident_zip ORDER BY created_date DESC) AS r FROM calls) WHERE r = 1;
-- name: nothing newer in the same zip
SELECT count(*) FROM calls a WHERE NOT EXISTS (SELECT 1 FROM calls b WHERE b.incident_zip = a.incident_zip AND b.created_date > a.created_date AND b.complaint_type = a.complaint_type);
