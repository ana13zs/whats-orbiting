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
    "Estaciones (ISS)": "https://celestrak.org/NORAD/elements/gp.php?GROUP=STATIONS&FORMAT=CSV",
    "Galileo (EU)": "https://celestrak.org/NORAD/elements/gp.php?GROUP=GALILEO&FORMAT=CSV",
    "GPS (US)": "https://celestrak.org/NORAD/elements/gp.php?GROUP=GPS-OPS&FORMAT=CSV",
    "Starlink (muestra)": "https://celestrak.org/NORAD/elements/gp.php?GROUP=STARLINK&FORMAT=CSV",
}
STARLINK_SUPGP_URL = "https://celestrak.org/NORAD/elements/supplemental/sup-gp.php?FILE=starlink&FORMAT=CSV"
MAX_PER_GROUP = {"Estaciones (ISS)": 30, "Galileo (EU)": 40, "GPS (US)": 40, "Starlink (muestra)": 200}
CITIES = {
    "Finlandia (Helsinki)": (60.1699, 24.9384), "España (Madrid)": (40.4168, -3.7038),
    "España (Málaga)": (36.7213, -4.4214), "Dinamarca (Copenhague)": (55.6761, 12.5683),
    "Países Bajos (Noordwijk)": (52.2389, 4.4446), "Reino Unido (Londres)": (51.5074, -0.1278),
    "Francia (París)": (48.8566, 2.3522), "EE. UU. (Washington, D.C.)": (38.9072, -77.0369), "Japón (Tokio)": (35.6762, 139.6503),
}
_TS = load.timescale()
_TLE_CACHE: dict[str, tuple[str, datetime]] = {}
_CACHE_DIR = Path(__file__).resolve().parents[1] / ".cache"
_CACHE_FILES = {
    "Estaciones (ISS)": "stations.csv", "Galileo (EU)": "galileo.csv",
    "GPS (US)": "gps-ops.csv", "Starlink (muestra)": "starlink.csv",
}
_WEATHER_CACHE: dict[tuple[float, float], tuple[dict, datetime]] = {}
TLE_WARNINGS: dict[str, str] = {}
_TLE_FAILURES: dict[str, tuple[str, datetime]] = {}
TLE_TTL_SECONDS = 7200
WEATHER_TTL_SECONDS = 900

def _download_csv(url: str) -> str:
    response = requests.get(
        url,
        headers={"User-Agent": "What's orbiting?/1.0 (public educational dashboard)", "Accept": "text/csv,text/plain,*/*"},
        timeout=25,
    )
    if response.status_code != 200:
        detail = " ".join(response.text.split())[:300]
        raise requests.HTTPError(f"HTTP {response.status_code}: {detail}", response=response)
    if not response.text.strip():
        raise ValueError("CelesTrak devolvió una respuesta vacía")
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
                cached = (cache_path.read_text(encoding="utf-8"), cached_time)
                _TLE_CACHE[group] = cached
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
            continue
        primary_blocked = bool(failure and now < failure[1])
        urls = [STARLINK_SUPGP_URL] if group == "Starlink (muestra)" and primary_blocked else ([] if primary_blocked else [CELESTRAK_URLS[group]])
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
                if group == "Starlink (muestra)" and url == CELESTRAK_URLS[group]:
                    urls.append(STARLINK_SUPGP_URL)
        if downloaded is not None:
            _TLE_CACHE[group] = (downloaded, now)
            result[group] = downloaded
            if downloaded_from_supgp:
                TLE_WARNINGS[group] = "Starlink cargado desde el conjunto suplementario SupGP de CelesTrak."
            try:
                _CACHE_DIR.mkdir(parents=True, exist_ok=True)
                cache_path.write_text(downloaded, encoding="utf-8")
                if group in _TLE_FAILURES:
                    message, retry_after = _TLE_FAILURES[group]
                    failure_path.write_text(json.dumps({"message": message, "retry_after": retry_after.isoformat()}), encoding="utf-8")
                else:
                    failure_path.unlink(missing_ok=True)
            except OSError as exc:
                logger.warning("No se pudo guardar la caché local de %s: %s", group, exc)
            continue
        if cached:
            result[group] = cached[0]
            TLE_WARNINGS[group] = "Se reutiliza la última caché orbital. " + " | ".join(str(exc) for _, exc in errors)
            continue
        if failure:
            message, retry_after = failure
            TLE_WARNINGS[group] = f"{message} Próximo intento GP como mínimo: {retry_after.strftime('%H:%M UTC')}."
        else:
            TLE_WARNINGS[group] = " | ".join(str(exc) for _, exc in errors) or "No se recibieron datos orbitales."
        failures.append(f"{group}: {TLE_WARNINGS[group]}")
        logger.warning("No se pudieron cargar datos para %s: %s", group, TLE_WARNINGS[group])
        if failure:
            try:
                _CACHE_DIR.mkdir(parents=True, exist_ok=True)
                failure_path.write_text(json.dumps({"message": failure[0], "retry_after": failure[1].isoformat()}), encoding="utf-8")
            except OSError as cache_exc:
                logger.warning("No se pudo persistir el bloqueo de %s: %s", group, cache_exc)
    if failures and not result:
        raise RuntimeError("No se pudieron descargar datos de CelesTrak. " + " | ".join(failures))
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
    result = {"cloud_cover": current.get("cloud_cover"), "is_day": bool(current["is_day"]) if current.get("is_day") is not None else None}
    _WEATHER_CACHE[key] = (result, now)
    return result

def _parse_tle_text(text: str, group: str):
    satellites = []
    for fields in csv.DictReader(io.StringIO(text)):
        name = (fields.get("OBJECT_NAME") or fields.get("NORAD_CAT_ID") or "Satélite desconocido").strip()
        try:
            satellites.append((name, EarthSatellite.from_omm(_TS, fields)))
        except (ValueError, KeyError, TypeError) as exc:
            logger.warning("OMM inválido, se omite %s: %s", name, exc)
        if len(satellites) >= MAX_PER_GROUP[group]: break
    return satellites

def compute_snapshot(tle_texts: dict[str, str], lat: float, lon: float) -> pd.DataFrame:
    columns = ["Nombre", "Constelación", "Azimut (°)", "Elevación (°)", "Distancia (km)", "Altitud (km)", "Velocidad (km/s)", "Régimen"]
    now = _TS.now()
    observer = wgs84.latlon(lat, lon)
    rows = []
    for group, text in tle_texts.items():
        for name, satellite in _parse_tle_text(text, group):
            try:
                geo = satellite.at(now)
                altitude = wgs84.subpoint(geo).elevation.km
                elevation, azimuth, distance = (satellite - observer).at(now).altaz()
                speed = float(np.linalg.norm(geo.velocity.km_per_s))
                regime = "LEO (<2.000 km)" if altitude < 2000 else "MEO (2.000–35.000 km)" if altitude < 35000 else "GEO (>35.000 km)"
                rows.append({"Nombre": name, "Constelación": group, "Azimut (°)": round(azimuth.degrees, 1), "Elevación (°)": round(elevation.degrees, 1), "Distancia (km)": round(distance.km), "Altitud (km)": round(altitude, 1), "Velocidad (km/s)": round(speed, 2), "Régimen": regime})
            except (ValueError, ArithmeticError) as exc: logger.debug("Propagación fallida para %s: %s", name, exc)
    return pd.DataFrame(rows, columns=columns)

def compute_elevation_curve(tle_texts: dict[str, str], sat_name: str, group: str, lat: float, lon: float, minutes: int = 120) -> pd.DataFrame:
    empty_columns = ["Tiempo (UTC)", "Elevación (°)"]
    if group not in tle_texts: return pd.DataFrame(columns=empty_columns)
    satellite = next((sat for name, sat in _parse_tle_text(tle_texts[group], group) if name == sat_name), None)
    if satellite is None: return pd.DataFrame(columns=empty_columns)
    start = _TS.now()
    times = _TS.tt_jd([start.tt + minute / 1440 for minute in range(0, minutes + 1, 2)])
    elevation, _, _ = (satellite - wgs84.latlon(lat, lon)).at(times).altaz()
    return pd.DataFrame({"Tiempo (UTC)": times.utc_datetime(), "Elevación (°)": elevation.degrees})
