-- name: newest call at each agency
SELECT agency, max(created_date) FROM calls GROUP BY agency;
-- name: share still open
SELECT avg(status <> 'Closed') FROM calls;
-- name: calls on one street grid square
SELECT count(*) FROM calls WHERE latitude BETWEEN 40.70 AND 40.71 AND longitude BETWEEN -73.95 AND -73.94;
-- name: ten longest waits
SELECT unique_key, julianday(closed_date) - julianday(created_date) AS days FROM calls WHERE closed_date <> '' ORDER BY days DESC LIMIT 10;
-- name: first call of the day in each borough
SELECT borough, substr(created_date, 1, 10) AS day, min(created_date) FROM calls GROUP BY borough, day;
-- name: latest noise calls
SELECT unique_key, descriptor FROM calls WHERE complaint_type LIKE 'Noise%' ORDER BY created_date DESC LIMIT 100;
-- name: calls by key range
SELECT count(*) FROM calls WHERE unique_key BETWEEN (SELECT min(unique_key) FROM calls) AND (SELECT min(unique_key) + 5000 FROM calls);
-- name: agencies working one lot
SELECT agency, count(*) FROM calls WHERE bbl = (SELECT bbl FROM calls WHERE bbl <> '' ORDER BY created_date LIMIT 1) GROUP BY agency;
-- name: different complaints per zip
SELECT incident_zip, count(DISTINCT complaint_type) FROM calls GROUP BY incident_zip;
-- name: running total by day
SELECT day, sum(n) OVER (ORDER BY day) FROM (SELECT substr(created_date, 1, 10) AS day, count(*) AS n FROM calls GROUP BY day);
-- name: every call sorted by place
SELECT unique_key FROM calls ORDER BY latitude, longitude;
-- name: earlier calls at the same spot, latest 50
SELECT a.unique_key, count(b.unique_key) FROM (SELECT * FROM calls ORDER BY created_date DESC LIMIT 50) a LEFT JOIN calls b ON b.latitude = a.latitude AND b.longitude = a.longitude AND b.created_date < a.created_date GROUP BY a.unique_key;
-- name: rank of each call in its board
SELECT count(*) FROM calls a WHERE (SELECT count(*) FROM calls b WHERE b.community_board = a.community_board AND b.unique_key < a.unique_key) = 5;
-- name: same complaint again within a day
SELECT count(*) FROM calls a WHERE EXISTS (SELECT 1 FROM calls b WHERE b.created_date > a.created_date AND b.created_date < datetime(a.created_date, '+1 day') AND b.latitude = a.latitude AND b.complaint_type = a.complaint_type);
-- name: pairs of agencies at one lot
SELECT a.agency, b.agency, count(*) FROM calls a JOIN calls b ON a.bbl = b.bbl AND a.agency < b.agency WHERE a.bbl <> '' GROUP BY 1, 2;
-- name: descriptors used by only one agency
SELECT descriptor FROM calls GROUP BY descriptor HAVING count(DISTINCT agency) = 1;
