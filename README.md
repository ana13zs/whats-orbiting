# What's Orbiting? · Orbital Intelligence

An interactive dashboard for exploring satellites above a selected location. It combines public orbital elements from CelesTrak, orbital calculations from Skyfield, and cloud cover and daylight conditions from Open-Meteo. The dashboard is built with Streamlit and Plotly. No API keys are required.

## Run locally

Requires Python 3.10 or later.

```bash
python -m pip install -r requirements.txt
streamlit run app.py
```

Streamlit opens the dashboard at <http://localhost:8501>. The first load requires an internet connection. Orbital elements are cached for two hours and weather conditions for 15 minutes. Use **Refresh data** to recalculate with fresh source requests when available.

## Deploy on Streamlit Community Cloud

1. Push this repository to GitHub.
2. Sign in to [Streamlit Community Cloud](https://share.streamlit.io/) with GitHub and select **Create app**.
3. Choose this repository, the `master` branch, and `app.py` as the entry point.
4. Deploy the app and share the public URL.

Streamlit Community Cloud installs dependencies from `requirements.txt` and runs the selected app file.

## Dashboard

- Select a city, satellite groups, and a minimum elevation threshold.
- Explore the sky plot, visible satellite counts, altitude distribution, altitude and speed scatter plot, and orbital regime donut.
- Filter the scatter by group, eccentricity, and orbital inclination.
- Select a group and satellite to view its predicted elevation over the next two hours.
- Expand the grouped satellite table and export all or above-threshold data to Excel, including a field guide.

## Data method and limitations

Skyfield propagates the orbital elements with SGP4 and calculates azimuth, elevation, distance, altitude, and speed for the selected observer. CelesTrak groups include space stations, Galileo, GPS, a sample of Starlink, and additional communication, weather, and Earth and space science groups. The app uses up to the per-group limits configured in `src/orbital_data.py`.

Satellite positions are calculated from the latest available orbital elements and are not real-time measurements. Viewing conditions are estimated from nighttime and Open-Meteo cloud cover below 30%; light pollution and local obstructions are not considered. TLE accuracy decreases over time.
