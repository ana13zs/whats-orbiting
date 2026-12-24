# What's Orbiting? · Orbital Intelligence

An interactive dashboard showing satellites from CelesTrak above a selected city, alongside current cloud cover and day/night conditions from Open-Meteo. It uses Dash, Skyfield, Pandas, and Plotly. None of the data sources require API keys. Orbital elements are downloaded as CSV/OMM, CelesTrak's current format; the local cache is kept for two hours and survives process restarts.

## Run locally

Requires Python 3.10 or later.

```bash
python -m pip install -r requirements.txt
python app.py
```

Open <http://127.0.0.1:8050>. The first load requires an internet connection. All groups are selected by default; the dashboard shows the orbital update time beside the last-updated timestamp. For the elevation forecast, choose a group first to narrow the satellite list. Orbital elements are cached for two hours and Open-Meteo data for 15 minutes. The Refresh button recalculates satellite positions and updates the weather while respecting the orbital cache, so it does not request groups from CelesTrak again before their next update.

## Deploy on Render

- Build command: `pip install -r requirements.txt`
- Start command: `gunicorn app:server --timeout 120`

## Method and limitations

Skyfield propagates orbital elements with SGP4 and calculates azimuth, elevation, distance, altitude, and speed for the observer. The dashboard includes space stations, Galileo, GPS, a sample of up to 200 Starlink satellites, and optional groups for Earth resources, weather, space and Earth science, synthetic aperture radar, Planet, Spire, OneWeb, Kuiper, Eutelsat, and SES. The elevation forecast covers the next two hours. Viewing conditions are estimated from nighttime and Open-Meteo cloud cover below 30%; light pollution and obstructions are not considered. TLE accuracy decreases over time.
