# SprawlPH (starter)
Minimal CLI to compute baseline sprawl metrics from OSM: intersection density, street length density, and average circuity for a given place/polygon.

## Install
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

## Run (place name)
python -m sprawlph.cli --place "Quezon City, Philippines" --out metrics.csv --gpkg out.gpkg

## Run (geojson polygon)
python -m sprawlph.cli --geojson data/metro_boundary.geojson --out metrics.csv

## Notes
- Keep runs small when testing (cities/parts of cities).
- This is the first building block. Later we'll add built-up masks, POIs, night lights, and scorecards.
