CREATE TABLE calls (
  unique_key INTEGER PRIMARY KEY, created_date TEXT, closed_date TEXT, agency TEXT, complaint_type TEXT, descriptor TEXT,
  incident_zip TEXT, bbl TEXT, borough TEXT, status TEXT, community_board TEXT, latitude REAL, longitude REAL);
CREATE INDEX calls_created ON calls(created_date);
CREATE INDEX calls_agency_status ON calls(agency, status);
CREATE INDEX calls_bbl ON calls(bbl);
