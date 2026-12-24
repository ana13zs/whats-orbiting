"""Fetch public TLE and weather data and propagate satellite positions."""

from __future__ import annotations

import logging
import csv
import io
import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import requests
from skyfield.api import EarthSatellite, load, wgs84

logger = logging.getLogger(__name__)
CELESTRAK_URLS = {
    "Space Stations (ISS)": "https://celestrak.org/NORAD/elements/gp.php?GROUP=STATIONS&FORMAT=CSV",
    "Galileo (EU)": "https://celestrak.org/NORAD/elements/gp.php?GROUP=GALILEO&FORMAT=CSV",
    "GPS (US)": "https://celestrak.org/NORAD/elements/gp.php?GROUP=GPS-OPS&FORMAT=CSV",
    "Starlink (sample)": "https://celestrak.org/NORAD/elements/gp.php?GROUP=STARLINK&FORMAT=CSV",
    "Earth Resources": "https://celestrak.org/NORAD/elements/gp.php?GROUP=RESOURCE&FORMAT=CSV",
    "Weather": "https://celestrak.org/NORAD/elements/gp.php?GROUP=WEATHER&FORMAT=CSV",
    "Space & Earth Science": "https://celestrak.org/NORAD/elements/gp.php?GROUP=SCIENCE&FORMAT=CSV",
    "Synthetic Aperture Radar": "https://celestrak.org/NORAD/elements/gp.php?GROUP=SAR&FORMAT=CSV",
    "Planet": "https://celestrak.org/NORAD/elements/gp.php?GROUP=PLANET&FORMAT=CSV",
    "Spire": "https://celestrak.org/NORAD/elements/gp.php?GROUP=SPIRE&FORMAT=CSV",
    "OneWeb": "https://celestrak.org/NORAD/elements/gp.php?GROUP=ONEWEB&FORMAT=CSV",
    "Kuiper": "https://celestrak.org/NORAD/elements/gp.php?GROUP=KUIPER&FORMAT=CSV",
    "Eutelsat": "https://celestrak.org/NORAD/elements/gp.php?GROUP=EUTELSAT&FORMAT=CSV",
    "SES": "https://celestrak.org/NORAD/elements/gp.php?GROUP=SES&FORMAT=CSV",
}
DISPLAY_GROUP_NAMES = {
    "Space Stations (ISS)": "Space stations",
    "Galileo (EU)": "Galileo",
    "GPS (US)": "GPS",
    "Starlink (sample)": "Starlink (sample)",
    "Earth Resources": "Earth observation",
    "Weather": "Weather satellites",
    "Space & Earth Science": "Space & Earth science",
    "Synthetic Aperture Radar": "Synthetic Aperture Radar (SAR)",
    "Planet": "Planet Labs",
    "Spire": "Spire Global",
    "OneWeb": "Eutelsat OneWeb",
    "Kuiper": "Amazon Leo",
    "Eutelsat": "Eutelsat Group",
    "SES": "SES",
}
STARLINK_SUPGP_URL = "https://celestrak.org/NORAD/elements/supplemental/sup-gp.php?FILE=starlink&FORMAT=CSV"
MAX_PER_GROUP = {
    "Space Stations (ISS)": 30, "Galileo (EU)": 40, "GPS (US)": 40, "Starlink (sample)": 200,
    "Earth Resources": 80, "Weather": 80, "Space & Earth Science": 80,
    "Synthetic Aperture Radar": 80, "Planet": 80, "Spire": 80,
    "OneWeb": 100, "Kuiper": 100, "Eutelsat": 80, "SES": 80,
}
CITIES = {
    "Argentina (Buenos Aires)": (-34.6037, -58.3816),
    "Australia (Sydney)": (-33.8688, 151.2093),
    "Austria (Vienna)": (48.2082, 16.3738),
    "Belgium (Brussels)": (50.8503, 4.3517),
    "Brazil (São Paulo)": (-23.5505, -46.6333),
    "Canada (Ottawa)": (45.4215, -75.6972),
    "Canada (Toronto)": (43.6532, -79.3832),
    "Canada (Vancouver)": (49.2827, -123.1207),
    "Chile (Santiago)": (-33.4489, -70.6693),
    "China (Beijing)": (39.9042, 116.4074),
    "Colombia (Bogotá)": (4.7110, -74.0721),
    "Czechia (Prague)": (50.0755, 14.4378),
    "Denmark (Copenhagen)": (55.6761, 12.5683),
    "Egypt (Cairo)": (30.0444, 31.2357),
    "Finland (Helsinki)": (60.1699, 24.9384),
    "France (Paris)": (48.8566, 2.3522),
    "Germany (Berlin)": (52.5200, 13.4050),
    "Germany (Munich)": (48.1351, 11.5820),
    "Greece (Athens)": (37.9838, 23.7275),
    "Iceland (Reykjavik)": (64.1466, -21.9426),
    "India (Mumbai)": (19.0760, 72.8777),
    "India (New Delhi)": (28.6139, 77.2090),
    "Indonesia (Jakarta)": (-6.2088, 106.8456),
    "Ireland (Dublin)": (53.3498, -6.2603),
    "Italy (Rome)": (41.9028, 12.4964),
    "Japan (Tokyo)": (35.6762, 139.6503),
    "Kenya (Nairobi)": (-1.2921, 36.8219),
    "Malaysia (Kuala Lumpur)": (3.1390, 101.6869),
    "Mexico (Mexico City)": (19.4326, -99.1332),
    "Netherlands (Noordwijk)": (52.2389, 4.4446),
    "New Zealand (Auckland)": (-36.8509, 174.7645),
    "Nigeria (Lagos)": (6.5244, 3.3792),
    "Norway (Oslo)": (59.9139, 10.7522),
    "Poland (Warsaw)": (52.2297, 21.0122),
    "Portugal (Lisbon)": (38.7223, -9.1393),
    "Saudi Arabia (Riyadh)": (24.7136, 46.6753),
    "Singapore (Singapore)": (1.3521, 103.8198),
    "South Africa (Cape Town)": (-33.9249, 18.4241),
    "South Korea (Seoul)": (37.5665, 126.9780),
    "Spain (Madrid)": (40.4168, -3.7038),
    "Spain (Malaga)": (36.7213, -4.4214),
    "Sweden (Stockholm)": (59.3293, 18.0686),
    "Switzerland (Geneva)": (46.2044, 6.1432),
    "Taiwan (Taipei)": (25.0330, 121.5654),
    "Thailand (Bangkok)": (13.7563, 100.5013),
    "Turkey (Istanbul)": (41.0082, 28.9784),
    "United Arab Emirates (Dubai)": (25.2048, 55.2708),
    "United Kingdom (London)": (51.5074, -0.1278),
    "United States (Los Angeles)": (34.0522, -118.2437),
    "United States (New York)": (40.7128, -74.0060),
    "United States (Washington, D.C.)": (38.9072, -77.0369),
}
_TS = load.timescale()
_TLE_CACHE: dict[str, tuple[str, datetime]] = {}
_CACHE_DIR = Path(__file__).resolve().parents[1] / ".cache"
_CACHE_FILES = {
    "Space Stations (ISS)": "stations.csv", "Galileo (EU)": "galileo.csv",
    "GPS (US)": "gps-ops.csv", "Starlink (sample)": "starlink.csv",
    "Earth Resources": "earth-resources.csv", "Weather": "weather.csv",
    "Space & Earth Science": "space-earth-science.csv", "Synthetic Aperture Radar": "synthetic-aperture-radar.csv",
    "Planet": "planet.csv", "Spire": "spire.csv", "OneWeb": "oneweb.csv",
    "Kuiper": "kuiper.csv", "Eutelsat": "eutelsat.csv", "SES": "ses.csv",
}
_BUNDLED_CACHE_DIR = Path(__file__).resolve().parents[1] / "data" / "orbital_snapshots"
_BUNDLED_GROUPS: set[str] = set()
_WEATHER_CACHE: dict[tuple[float, float], tuple[dict, datetime]] = {}
TLE_WARNINGS: dict[str, str] = {}
_TLE_FAILURES: dict[str, tuple[str, datetime]] = {}
TLE_TTL_SECONDS = 7200
WEATHER_TTL_SECONDS = 900

def _download_csv(url: str) -> str:
    response = requests.get(
        url,
        headers={"User-Agent": "What's orbiting?/1.0 (public educational dashboard)", "Accept": "text/csv,text/plain,*/*"},
        timeout=5,
    )
    if response.status_code != 200:
        detail = " ".join(response.text.split())[:300]
        raise requests.HTTPError(f"HTTP {response.status_code}: {detail}", response=response)
    if not response.text.strip():
        raise ValueError("CelesTrak returned an empty response")
    return response.text

def load_tle_texts(selected_groups: tuple[str, ...], refresh: bool = False) -> dict[str, str]:
    """Load OMM CSV, reusing a disk cache for at least the provider's 2 h update cycle.

    ``refresh`` is retained for compatibility with the dashboard button, but does
    not bypass the cache: CelesTrak enforces one Starlink download per update.
    """
    del refresh
    now = datetime.now(timezone.utc)
    result = {}
    failures = []
    TLE_WARNINGS.clear()
    for group in selected_groups:
        if group not in CELESTRAK_URLS: continue
        cached = _TLE_CACHE.get(group)
        cache_path = _CACHE_DIR / _CACHE_FILES[group]
        failure_path = _CACHE_DIR / f"{_CACHE_FILES[group]}.failure.json"
        if cached is None and cache_path.is_file():
            try:
                cached_time = datetime.fromtimestamp(cache_path.stat().st_mtime, timezone.utc)
                cached_text = cache_path.read_text(encoding="utf-8")
                if cached_text.lstrip().startswith("OBJECT_NAME,"):
                    cached = (cached_text, cached_time)
                    _TLE_CACHE[group] = cached
                else:
                    logger.warning("Ignoring invalid orbital cache for %s", group)
            except OSError:
                cached = None
        if cached is None:
            bundled_path = _BUNDLED_CACHE_DIR / _CACHE_FILES[group]
            if bundled_path.is_file():
                try:
                    # Treat the bundled snapshot as available for this process lifetime
                    # so a cold deployment can render immediately without 14 timeouts.
                    cached = (bundled_path.read_text(encoding="utf-8"), now)
                    _TLE_CACHE[group] = cached
                    _BUNDLED_GROUPS.add(group)
                    TLE_WARNINGS[group] = "Using the bundled CelesTrak snapshot; live data may be newer."
                except OSError:
                    cached = None
        failure = _TLE_FAILURES.get(group)
        if failure is None and failure_path.is_file():
            try:
                saved_failure = json.loads(failure_path.read_text(encoding="utf-8"))
                failure = (saved_failure["message"], datetime.fromisoformat(saved_failure["retry_after"]))
                _TLE_FAILURES[group] = failure
            except (OSError, ValueError, KeyError, TypeError):
                failure = None
        if cached and (now - cached[1]).total_seconds() < TLE_TTL_SECONDS:
            result[group] = cached[0]
            if group in _BUNDLED_GROUPS:
                TLE_WARNINGS[group] = "Using the bundled CelesTrak snapshot; live data may be newer."
            continue
        primary_blocked = bool(failure and now < failure[1])
        urls = [STARLINK_SUPGP_URL] if group == "Starlink (sample)" and primary_blocked else ([] if primary_blocked else [CELESTRAK_URLS[group]])
        errors = []
        downloaded = None
        downloaded_from_supgp = False
        for url in urls:
            try:
                downloaded = _download_csv(url)
                downloaded_from_supgp = url == STARLINK_SUPGP_URL
                break
            except (requests.RequestException, ValueError) as exc:
                errors.append((url, exc))
                # Do not retry a blocked GP URL before its next update.
                if url == CELESTRAK_URLS[group] and "HTTP 403" in str(exc):
                    message = str(exc)
                    retry_after = now.replace(microsecond=0) + timedelta(seconds=TLE_TTL_SECONDS)
                    match = re.search(r"last successful download .*? at (\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2} UTC)", message, re.IGNORECASE)
                    if match:
                        try:
                            retry_after = datetime.strptime(match.group(1), "%Y-%m-%d %H:%M:%S UTC").replace(tzinfo=timezone.utc) + timedelta(seconds=TLE_TTL_SECONDS)
                        except ValueError:
                            pass
                    _TLE_FAILURES[group] = (message, retry_after)
                    failure = _TLE_FAILURES[group]
                    primary_blocked = True
                if group == "Starlink (sample)" and url == CELESTRAK_URLS[group]:
                    urls.append(STARLINK_SUPGP_URL)
        if downloaded is None and errors and not failure:
            message = " | ".join(str(exc) for _, exc in errors)
            failure = (message, now + timedelta(minutes=15))
            _TLE_FAILURES[group] = failure
        if downloaded is not None:
            _TLE_CACHE[group] = (downloaded, now)
            _BUNDLED_GROUPS.discard(group)
            result[group] = downloaded
            if downloaded_from_supgp:
                TLE_WARNINGS[group] = "Starlink loaded from CelesTrak's supplemental SupGP dataset."
            try:
                _CACHE_DIR.mkdir(parents=True, exist_ok=True)
                cache_path.write_text(downloaded, encoding="utf-8")
                if group in _TLE_FAILURES:
                    message, retry_after = _TLE_FAILURES[group]
                    failure_path.write_text(json.dumps({"message": message, "retry_after": retry_after.isoformat()}), encoding="utf-8")
                else:
                    failure_path.unlink(missing_ok=True)
            except OSError as exc:
                logger.warning("Could not save local cache for %s: %s", group, exc)
            continue
        if cached:
            result[group] = cached[0]
            TLE_WARNINGS[group] = "Reusing the latest orbital cache. " + " | ".join(str(exc) for _, exc in errors)
            continue
        if failure:
            message, retry_after = failure
            TLE_WARNINGS[group] = f"{message} Earliest next GP retry: {retry_after.strftime('%H:%M UTC')}."
        else:
            TLE_WARNINGS[group] = " | ".join(str(exc) for _, exc in errors) or "No orbital data was received."
        failures.append(f"{group}: {TLE_WARNINGS[group]}")
        logger.warning("Could not load data for %s: %s", group, TLE_WARNINGS[group])
        if failure:
            try:
                _CACHE_DIR.mkdir(parents=True, exist_ok=True)
                failure_path.write_text(json.dumps({"message": failure[0], "retry_after": failure[1].isoformat()}), encoding="utf-8")
            except OSError as cache_exc:
                logger.warning("Could not persist the retry block for %s: %s", group, cache_exc)
    if failures and not result:
        raise RuntimeError("Could not download data from CelesTrak. " + " | ".join(failures))
    return result

def get_sky_conditions(lat: float, lon: float, refresh: bool = False) -> dict:
    key = (round(lat, 4), round(lon, 4))
    now = datetime.now(timezone.utc)
    cached = _WEATHER_CACHE.get(key)
    if not refresh and cached and (now - cached[1]).total_seconds() < WEATHER_TTL_SECONDS:
        return cached[0]
    response = requests.get("https://api.open-meteo.com/v1/forecast", params={"latitude": lat, "longitude": lon, "current": "cloud_cover,is_day", "timezone": "UTC"}, timeout=15)
    response.raise_for_status()
    current = response.json()["current"]
    is_day_value = current.get("is_day")
    result = {"cloud_cover": current.get("cloud_cover"), "is_day": bool(int(is_day_value)) if is_day_value is not None else None}
    _WEATHER_CACHE[key] = (result, now)
    return result

def _parse_tle_text(text: str, group: str):
    satellites = []
    for fields in csv.DictReader(io.StringIO(text)):
        name = (fields.get("OBJECT_NAME") or fields.get("NORAD_CAT_ID") or "Unknown satellite").strip()
        try:
            satellites.append((name, EarthSatellite.from_omm(_TS, fields)))
        except (ValueError, KeyError, TypeError) as exc:
            logger.warning("Invalid OMM record; skipping %s: %s", name, exc)
        if len(satellites) >= MAX_PER_GROUP[group]: break
    return satellites

def compute_snapshot(tle_texts: dict[str, str], lat: float, lon: float) -> pd.DataFrame:
    columns = ["Snapshot time (UTC)", "Observer latitude (°)", "Observer longitude (°)", "Observer height (m)", "Name", "Group", "NORAD catalog ID", "Object ID", "Orbital element epoch (UTC)", "Mean motion (rev/day)", "Mean motion derivative", "Mean motion second derivative", "Eccentricity", "Inclination (°)", "RAAN (°)", "Argument of pericenter (°)", "Mean anomaly (°)", "BSTAR", "Element set number", "Revolutions at epoch", "Ephemeris type", "Classification", "Azimuth (°)", "Elevation (°)", "Distance (km)", "Altitude (km)", "Speed (km/s)", "Regime"]
    source_fields = {
        "NORAD catalog ID": "NORAD_CAT_ID", "Object ID": "OBJECT_ID", "Orbital element epoch (UTC)": "EPOCH",
        "Mean motion (rev/day)": "MEAN_MOTION", "Mean motion derivative": "MEAN_MOTION_DOT", "Mean motion second derivative": "MEAN_MOTION_DDOT",
        "Eccentricity": "ECCENTRICITY", "Inclination (°)": "INCLINATION",
        "RAAN (°)": "RA_OF_ASC_NODE", "Argument of pericenter (°)": "ARG_OF_PERICENTER",
        "Mean anomaly (°)": "MEAN_ANOMALY", "BSTAR": "BSTAR", "Element set number": "ELEMENT_SET_NO",
        "Revolutions at epoch": "REV_AT_EPOCH", "Ephemeris type": "EPHEMERIS_TYPE", "Classification": "CLASSIFICATION_TYPE",
    }
    now = _TS.now()
    snapshot_time = now.utc_datetime().isoformat()
    observer = wgs84.latlon(lat, lon)
    rows = []
    for group, text in tle_texts.items():
        source_by_name = {
            (fields.get("OBJECT_NAME") or fields.get("NORAD_CAT_ID") or "Unknown satellite").strip(): fields
            for fields in csv.DictReader(io.StringIO(text))
        }
        for name, satellite in _parse_tle_text(text, group):
            try:
                geo = satellite.at(now)
                altitude = wgs84.subpoint(geo).elevation.km
                elevation, azimuth, distance = (satellite - observer).at(now).altaz()
                speed = float(np.linalg.norm(geo.velocity.km_per_s))
                regime = "LEO (<2,000 km)" if altitude < 2000 else "MEO (2,000–35,000 km)" if altitude < 35000 else "GEO (>35,000 km)"
                source = source_by_name.get(name, {})
                row = {"Snapshot time (UTC)": snapshot_time, "Observer latitude (°)": lat, "Observer longitude (°)": lon, "Observer height (m)": 0, "Name": name, "Group": group}
                row.update({label: source.get(field) for label, field in source_fields.items()})
                row.update({f"OMM {field}": value for field, value in source.items()})
                row.update({"Azimuth (°)": round(azimuth.degrees, 1), "Elevation (°)": round(elevation.degrees, 1), "Distance (km)": round(distance.km), "Altitude (km)": round(altitude, 1), "Speed (km/s)": round(speed, 2), "Regime": regime})
                rows.append(row)
            except (ValueError, ArithmeticError) as exc: logger.debug("Propagation failed for %s: %s", name, exc)
    omm_columns = set()
    for text in tle_texts.values():
        reader = csv.DictReader(io.StringIO(text))
        omm_columns.update(f"OMM {field}" for field in (reader.fieldnames or []))
    return pd.DataFrame(rows).reindex(columns=columns + sorted(omm_columns))

def compute_elevation_curve(tle_texts: dict[str, str], sat_name: str, group: str, lat: float, lon: float, minutes: int = 120) -> pd.DataFrame:
    empty_columns = ["Time (UTC)", "Elevation (°)"]
    if group not in tle_texts: return pd.DataFrame(columns=empty_columns)
    satellite = next((sat for name, sat in _parse_tle_text(tle_texts[group], group) if name == sat_name), None)
    if satellite is None: return pd.DataFrame(columns=empty_columns)
    start = _TS.now()
    times = _TS.tt_jd([start.tt + minute / 1440 for minute in range(0, minutes + 1, 2)])
    elevation, _, _ = (satellite - wgs84.latlon(lat, lon)).at(times).altaz()
    curve = pd.DataFrame({"Time (UTC)": times.utc_datetime(), "Elevation (°)": elevation.degrees})
    epoch = satellite.epoch.utc_datetime()
    curve.attrs["orbital_epoch_utc"] = epoch
    curve.attrs["orbital_element_age_days"] = (start.utc_datetime() - epoch).total_seconds() / 86400
    return curve
