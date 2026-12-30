# Data licences

The MIT licence in this repo covers the code only.

## New York City 311 Service Requests

- Page: https://data.cityofnewyork.us/Social-Services/311-Service-Requests/erm2-nwe9
- Terms: the NYC Open Data FAQ says "Open Data belongs to all New Yorkers. There are no restrictions on the use of Open Data." (https://www.nyc.gov/opendata/get-started/FAQs, read 2026-12-30). The dataset's own record names no separate licence. The general nyc.gov website terms (https://www.nyc.gov/main/terms-of-use, read the same day) reserve rights in the website's own content and do not mention datasets.
- Fetched 2026-12-30 with `scripts/fetch.py`: the city's documented data API, one request per month for January to October 2020, two seconds apart, each month once. 13 columns, without street addresses.
- In this repo: no rows. `study/` holds query times, plans and row counts measured on the data.

## Demo table

`uv run plancliff demo` builds a made-up shop table from a fixed random seed. It is synthetic data and describes no real shop or person.
