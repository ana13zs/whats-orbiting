"""What's Orbiting? — satellite visibility dashboard built with Streamlit."""

from datetime import datetime, timezone
from html import escape, unescape
from io import BytesIO
import re
import time

_STARTUP_TIMER = time.perf_counter()


def _startup_checkpoint(label):
    elapsed = time.perf_counter() - _STARTUP_TIMER
    print(f"[STARTUP] +{elapsed:.3f}s {label}", flush=True)


_startup_checkpoint("app.py execution started")

import pandas as pd
_startup_checkpoint("pandas imported")
import requests
_startup_checkpoint("requests imported")
import streamlit as st
_startup_checkpoint("streamlit imported")

from src.orbital_data import CITIES, CELESTRAK_URLS, DISPLAY_GROUP_NAMES, TLE_WARNINGS, compute_elevation_curve, compute_snapshot, get_sky_conditions, load_tle_texts
from src.visualizations import empty_fig, make_altitude_speed_panel, make_elevation_line, make_regime_donut, make_skyplot, make_visible_bars
_startup_checkpoint("application modules imported")

st.set_page_config(page_title="What's Orbiting? · Orbital Intelligence", layout="wide")


@st.cache_data(ttl=86400, show_spinner=False)
def get_apod_image():
    try:
        response = requests.get("https://science.nasa.gov/wp-json/wp/v2/apod-basic", timeout=10)
        response.raise_for_status()
        data = response.json()
        item = data[0] if isinstance(data, list) else data
        image_url = item.get("hdurl") or item.get("image_url")
        if item.get("media_type") != "image" or not image_url:
            return None
        credit = item.get("copyright") or item.get("credit") or "NASA"
        credit = " ".join(unescape(re.sub(r"<[^>]*>", " ", credit)).split())
        return {"url": image_url, "title": item.get("title", "Astronomy Picture of the Day"), "credit": credit,
                "permalink": item.get("permalink") or "https://science.nasa.gov/solar-system/astronomy-picture-of-the-day/"}
    except (requests.RequestException, ValueError, KeyError, TypeError):
        return None


def group_label(group):
    return DISPLAY_GROUP_NAMES.get(group, group)


def plot(fig, key, height=400):
    fig.update_layout(height=height)
    st.plotly_chart(fig, key=key, width="stretch", config={"displaylogo": False})


def make_excel(snapshot, suffix):
    data = snapshot.copy()
    data["Group"] = data["Group"].map(DISPLAY_GROUP_NAMES).fillna(data["Group"])
    guide = pd.DataFrame([
        ("Name / Group", "Satellite name and display name of its CelesTrak source group."),
        ("Snapshot time / observer coordinates", "UTC calculation time and observer latitude, longitude, and assumed height (0 m)."),
        ("OMM columns", "Fields supplied by the CelesTrak OMM CSV, including identifiers, epoch, orbital elements, and metadata."),
        ("Named orbital element columns", "Readable copies of the OMM inputs used by Skyfield/SGP4; angles are in degrees."),
        ("Azimuth / Elevation / Distance", "Calculated at the selected observer location and snapshot time."),
        ("Altitude / Speed / Regime", "Calculated altitude, inertial speed, and LEO/MEO/GEO band."),
    ], columns=["Columns", "Meaning"])
    buffer = BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        data.to_excel(writer, sheet_name="Satellite snapshot", index=False)
        guide.to_excel(writer, sheet_name="Field guide", index=False)
        for sheet in writer.book.worksheets:
            sheet.freeze_panes = "A2"
            sheet.auto_filter.ref = sheet.dimensions
            for cells in sheet.columns:
                width = min(max(max(len(str(cell.value or "")) for cell in cells) + 2, 12), 58)
                sheet.column_dimensions[cells[0].column_letter].width = width
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-UTC")
    return buffer.getvalue(), f"whats-orbiting-{suffix}-{timestamp}.xlsx"


_phase_started = time.perf_counter()
apod = get_apod_image()
print(f"[PERF] APOD lookup (cached after first success): {time.perf_counter() - _phase_started:.3f}s", flush=True)
background = f"background-image:linear-gradient(rgba(7,11,18,.72),rgba(7,11,18,.86)),url('{apod['url']}');" if apod else ""
st.markdown(f"""<style>
.stApp {{ background:radial-gradient(ellipse at 50% -18%,rgba(12,74,110,.25),transparent 58%),#070b12; {background} background-position:center;background-size:cover;background-attachment:fixed; color:#e2e8f0; }}
[data-testid="stHeader"] {{ background:rgba(7,11,18,.15); }}
.stMainBlockContainer [data-testid="stVerticalBlockBorderWrapper"],
div[data-testid="stVerticalBlockBorderWrapper"] {{ background-color:#11161f !important;background-image:none !important;border:1px solid #202b3a !important;border-radius:12px !important; }}
div[data-testid="stVerticalBlockBorderWrapper"] > div,
div[data-testid="stVerticalBlockBorderWrapper"] > div > div {{ background-color:#11161f !important;background-image:none !important;border-radius:12px !important; }}
.st-key-skyplot-card, .st-key-visible-bars-card, .st-key-orbital-filter-card,
.st-key-orbital-combined-card, .st-key-prediction-card, .st-key-donut-card,
.st-key-visible-table-card, .st-key-export-card {{
    background:#11161f !important;background-color:#11161f !important;background-image:none !important;
    border:1px solid #202b3a !important;border-radius:12px !important;
}}
.st-key-skyplot-card > div, .st-key-visible-bars-card > div, .st-key-orbital-filter-card > div,
.st-key-orbital-combined-card > div, .st-key-prediction-card > div, .st-key-donut-card > div,
.st-key-visible-table-card > div, .st-key-export-card > div {{
    background:#11161f !important;background-color:#11161f !important;background-image:none !important;
}}
[data-testid="stExpander"] details {{ background-color:#11161f !important;background-image:none !important;border:1px solid #202b3a !important;border-radius:10px !important; }}
[data-testid="stExpander"] summary,
[data-testid="stExpander"] details > div {{ background-color:#11161f !important;background-image:none !important;border-radius:10px !important; }}
[data-testid="stDataFrame"] {{ background-color:#11161f !important;border:1px solid #202b3a !important;border-radius:8px !important;overflow:hidden; }}
[data-testid="stMetric"] {{ background:#11161f;border:1px solid #202b3a;border-radius:12px;padding:14px 16px; }}
[data-testid="stMetricLabel"] {{ color:#94a3b8; }} [data-testid="stMetricValue"] {{ color:#06b6d4; }}
.sky-hero {{ background:linear-gradient(90deg,rgba(17,22,31,.98),rgba(17,22,31,.82));border:1px solid #202b3a;border-radius:12px;padding:20px 24px;margin:0 0 12px; }}
.sky-title {{ color:#06b6d4;font-size:2.4rem;font-weight:800;letter-spacing:.11em;margin:0; }}
.sky-subtitle {{ color:#cbd5e1;font-size:.9rem;letter-spacing:.04em; }}
.sky-section-title {{ color:#94a3b8;font-size:.78rem;letter-spacing:.06em;text-transform:uppercase;margin:0 0 .4rem; }}
.sky-help {{ color:#aab8ca;font-size:.82rem;line-height:1.55; }}
.sky-control-spacer {{ height:38px; }}
.sky-legend {{ display:flex;flex-direction:column;gap:7px;padding:10px 0 0 12px;border-left:1px solid #202b3a;color:#e2e8f0;font-size:.84rem; }}
.sky-legend-item {{ display:flex;align-items:center;gap:9px; }} .sky-swatch {{ width:11px;height:11px;border-radius:50%;flex:0 0 11px; }}
.sky-shared-legend {{ display:flex;flex-wrap:wrap;align-items:center;gap:8px 16px;margin:2px 0 12px;padding:10px 12px;background:#0d131c;border:1px solid #202b3a;border-radius:9px;color:#e2e8f0;font-size:.78rem; }}
.sky-shared-legend .sky-legend-item {{ white-space:nowrap;gap:7px; }}
[data-testid="stMultiSelect"] [data-baseweb="tag"] {{ background:#1b2735 !important;border:1px solid #334155 !important; }}
[data-testid="stMultiSelect"] [data-baseweb="tag"] span {{ color:#e2e8f0 !important; }}
[data-testid="stMultiSelect"] [data-baseweb="tag"] svg {{ fill:#94a3b8 !important; }}
[data-testid="stSelectbox"] [data-baseweb="select"] > div,
[data-testid="stMultiSelect"] [data-baseweb="select"] > div {{ background:#1b2735 !important;border-color:#334155 !important;color:#e2e8f0 !important; }}
[data-testid="stSlider"] [data-baseweb="slider"] div[role="slider"] {{ background:#06b6d4 !important;border-color:#06b6d4 !important; }}
.sky-footer {{ color:#cbd5e1;font-size:.76rem;line-height:1.6;background:rgba(11,15,23,.78);border:0;border-radius:0;padding:10px 14px;margin-top:8px; }} .sky-footer a {{ color:#67e8f9; }}
</style>""", unsafe_allow_html=True)

with st.sidebar:
    st.header("Observer settings")
    city_names = list(CITIES)
    city = st.selectbox("Observer location", city_names,
                        index=city_names.index("Finland (Helsinki)") if "Finland (Helsinki)" in city_names else 0,
                        format_func=lambda value: f"{value.split(' (')[1][:-1]}, {value.split(' (')[0]}")
    select_all = st.checkbox("Select all groups", value=True)
    if select_all:
        groups = list(CELESTRAK_URLS)
        st.caption(f"All {len(groups)} groups selected")
    else:
        groups = st.multiselect("Constellations / groups", list(CELESTRAK_URLS), default=list(CELESTRAK_URLS), format_func=group_label)
    min_elevation = st.slider("Minimum elevation", 0, 45, 10, 1, format="%d°")
    refresh = st.button("Refresh data", type="primary", width="stretch")

if not groups:
    st.warning("Select at least one orbital group to load the dashboard.")
    st.stop()

latitude, longitude = CITIES[city]
with st.spinner("Loading orbital and weather data…"):
    load_error = None
    try:
        _phase_started = time.perf_counter()
        tle_texts = load_tle_texts(tuple(sorted(groups)), refresh=refresh)
        print(f"[PERF] TLE load for {len(groups)} groups: {time.perf_counter() - _phase_started:.3f}s; loaded {len(tle_texts)} groups", flush=True)
        _phase_started = time.perf_counter()
        satellites = compute_snapshot(tle_texts, latitude, longitude)
        print(f"[PERF] compute_snapshot for {len(satellites)} satellites: {time.perf_counter() - _phase_started:.3f}s", flush=True)
    except Exception as exc:
        tle_texts = {}
        load_error = str(exc)
        satellites = pd.DataFrame(columns=["Name", "Group", "Azimuth (°)", "Elevation (°)", "Distance (km)", "Altitude (km)", "Speed (km/s)", "Regime", "Eccentricity", "Inclination (°)"])
    try:
        _phase_started = time.perf_counter()
        weather = get_sky_conditions(latitude, longitude, refresh=refresh)
        print(f"[PERF] Weather lookup: {time.perf_counter() - _phase_started:.3f}s; source={weather.get('source', 'unknown')}", flush=True)
    except Exception:
        weather = {"cloud_cover": None, "is_day": None}

now = datetime.now(timezone.utc).strftime("UTC · %d/%m/%Y %H:%M")
st.markdown(f'<div class="sky-hero"><div class="sky-title">What\'s orbiting?</div><div class="sky-subtitle">LIVE SKY VIEW · Track satellites above any location <span style="float:right">{now}</span></div></div>', unsafe_allow_html=True)
st.divider()

status_items = []
rank = {"success": 0, "info": 1, "warning": 2, "error": 3}
status_color = "info"


def add_status(message, color):
    global status_color
    status_items.append((message, color))
    if rank[color] > rank[status_color]:
        status_color = color


if load_error:
    add_status(f"Orbital data error: {load_error}", "error")
missing = [group for group in groups if group not in tle_texts]
other_warnings = {group: message for group, message in TLE_WARNINGS.items() if group not in missing}
orbital_data_notice = bool(missing or other_warnings)
if weather.get("source") == "snapshot" and weather.get("updated_at"):
    weather_updated = datetime.fromisoformat(weather["updated_at"]).astimezone(timezone.utc)
    add_status(f"Using saved Open-Meteo data from {weather_updated:%Y-%m-%d %H:%M UTC}.", "warning")
if weather["cloud_cover"] is None:
    add_status("Weather data could not be loaded from Open-Meteo or the saved snapshot.", "warning")
elif weather["is_day"]:
    if weather["cloud_cover"] >= 70:
        add_status(f"Daylight and very cloudy skies ({weather['cloud_cover']}% cloud cover) make satellite spotting unlikely in {city}.", "error")
    elif weather["cloud_cover"] >= 30:
        add_status(f"Daylight and cloudy skies ({weather['cloud_cover']}% cloud cover) make satellite spotting unlikely in {city}.", "warning")
    else:
        add_status(f"Daylight makes satellite spotting unlikely in {city} ({weather['cloud_cover']}% cloud cover).", "info")
elif weather["cloud_cover"] < 30:
    add_status(f"Suitable for visual observation · night and clear skies ({weather['cloud_cover']}% cloud cover).", "success")
elif weather["cloud_cover"] < 70:
    add_status(f"Partial viewing conditions · night with scattered clouds ({weather['cloud_cover']}%).", "warning")
else:
    add_status(f"Very cloudy skies · {weather['cloud_cover']}% cloud cover in {city}.", "error")
for message, color in status_items:
    getattr(st, color)(message)

visible = satellites[satellites["Elevation (°)"] >= min_elevation].copy() if not satellites.empty else satellites.copy()
kpis = st.columns(5)
kpi_labels = ["Satellites analyzed", f"Above threshold ({min_elevation}°)", "Maximum elevation", "Average speed", "Cloud cover"]
kpi_values = [str(len(satellites)), str(len(visible)), f"{visible['Elevation (°)'].max():.1f}°" if not visible.empty else "—",
              f"{satellites['Speed (km/s)'].mean():.2f} km/s" if not satellites.empty else "—",
              f"{weather['cloud_cover']}%" if weather["cloud_cover"] is not None else "N/A"]
for column, label, value in zip(kpis, kpi_labels, kpi_values):
    column.metric(label, value)

sky_col, bars_col = st.columns([7, 5], gap="medium")
with sky_col, st.container(border=True, key="skyplot-card"):
    title_col, reset_col = st.columns([5, 1], gap="small")
    with title_col:
        st.markdown('<div class="sky-section-title">Sky plot · position above the horizon</div>', unsafe_allow_html=True)
    with reset_col:
        if st.button("Reset view", key="reset-skyplot"):
            st.session_state["skyplot_reset"] = st.session_state.get("skyplot_reset", 0) + 1
    plot(make_skyplot(visible, min_elevation), f"skyplot-{st.session_state.get('skyplot_reset', 0)}", 440)
    st.markdown('<div class="sky-help"><b>How to read it:</b> each point is a satellite. Direction around the circle is azimuth: N at the top, E to the right, S at the bottom, and W to the left. Distance from the center represents elevation: the edge is 0° (horizon), the center is 90° (overhead). Color identifies the group; hover for satellite details.</div>', unsafe_allow_html=True)
with bars_col, st.container(border=True, key="visible-bars-card"):
    title_col, spacer_col = st.columns([5, 1], gap="small")
    with title_col:
        st.markdown('<div class="sky-section-title">Visible satellites by group</div>', unsafe_allow_html=True)
    with spacer_col:
        st.markdown('<div class="sky-control-spacer"></div>', unsafe_allow_html=True)
    plot(make_visible_bars(visible), "visible-bars", 520)

with st.container(border=True, key="orbital-combined-card"):
    st.markdown('<div class="sky-section-title">Orbital altitude distribution and speed</div>', unsafe_allow_html=True)
    st.caption("Eccentricity and orbit inclination filters apply to both plots below. Use the shared legend to filter groups.")
    eccentricity_col, inclination_col = st.columns([1, 1], gap="medium")
    with eccentricity_col:
        eccentricity_range = st.slider("Eccentricity · point size", 0.0, 1.0, (0.0, 1.0), 0.05, key="eccentricity")
    with inclination_col:
        inclination_range = st.slider("Inclination orbit · point shape", 0, 180, (0, 180), key="inclination-range")
        include_unknown_inclination = st.checkbox("Include unknown inclination", value=True, key="include-unknown-inclination")
    chart_data = satellites.copy()
    if not chart_data.empty:
        eccentricity = pd.to_numeric(chart_data["Eccentricity"], errors="coerce").fillna(0)
        inclination = pd.to_numeric(chart_data["Inclination (°)"], errors="coerce")
        keep = inclination.between(*inclination_range, inclusive="both")
        if include_unknown_inclination:
            keep |= inclination.isna()
        chart_data = chart_data[eccentricity.between(*eccentricity_range, inclusive="both") & keep]
    plot(make_altitude_speed_panel(chart_data, chart_data), "altitude-speed-panel", 500)

prediction_col, donut_col = st.columns([2.25, 1], gap="medium")
with prediction_col, st.container(border=True, key="prediction-card"):
    st.markdown('<div class="sky-section-title">Elevation profile · next 2 hours</div>', unsafe_allow_html=True)
    if satellites.empty:
        plot(empty_fig("Choose a satellite to view its profile"), "elevation-empty", 430)
    else:
        group_select_col, satellite_select_col = st.columns([1, 1.5], gap="medium")
        with group_select_col:
            satellite_group = st.selectbox("Satellite group", sorted(satellites["Group"].unique()), format_func=group_label, key="prediction-group")
        group_rows = satellites[satellites["Group"] == satellite_group].sort_values("Elevation (°)", ascending=False)
        with satellite_select_col:
            satellite_name = st.selectbox("Satellite", group_rows["Name"].tolist(), format_func=lambda name: f"{name} ({group_rows.loc[group_rows['Name'].eq(name), 'Elevation (°)'].iloc[0]:.1f}°)", key="prediction-satellite")
        curve = compute_elevation_curve(tle_texts, satellite_name, satellite_group, latitude, longitude)
        plot(make_elevation_line(curve, satellite_name, min_elevation), "elevation-line", 470)
        if not curve.empty:
            orbital_epoch = curve.attrs["orbital_epoch_utc"]
            element_age_days = curve.attrs["orbital_element_age_days"]
            # st.caption(
            #     f"Orbital elements epoch: {orbital_epoch.strftime('%Y-%m-%d %H:%M:%S UTC')} · "
            #     f"{element_age_days:.1f} days old"
            # )

with donut_col, st.container(border=True, key="donut-card"):
    st.markdown('<div class="sky-section-title">Orbital regime breakdown</div>', unsafe_allow_html=True)
    plot(make_regime_donut(satellites), "regime-donut", 555)

with st.container(border=True, key="visible-table-card"):
    st.markdown('<div class="sky-section-title">Visible satellite details</div>', unsafe_allow_html=True)
    with st.expander(f"Satellites above the threshold ({min_elevation}°)"):
        if visible.empty:
            st.caption("No satellites are above the minimum elevation right now.")
        else:
            table = visible.copy()
            table["Group"] = table["Group"].map(DISPLAY_GROUP_NAMES).fillna(table["Group"])
            for name, rows in table.groupby("Group", sort=True):
                count = len(rows)
                with st.expander(f"{name} · {count} satellite" if count == 1 else f"{name} · {count} satellites"):
                    columns = ["Name", "Azimuth (°)", "Elevation (°)", "Distance (km)", "Altitude (km)", "Speed (km/s)", "Regime"]
                    st.dataframe(rows[columns].sort_values("Elevation (°)", ascending=False), hide_index=True, width="stretch")

with st.container(border=True, key="export-card"):
    st.markdown('<div class="sky-section-title">Export snapshot</div>', unsafe_allow_html=True)
    download_all, download_visible = st.columns(2)
    if not satellites.empty:
        all_data, all_name = make_excel(satellites, "all")
        visible_data, visible_name = make_excel(visible, "visible")
        download_all.download_button("Download all", all_data, file_name=all_name, mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", width="stretch")
        download_visible.download_button("Download visible", visible_data, file_name=visible_name, mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", width="stretch", disabled=visible.empty)
    else:
        download_all.button("Download all", disabled=True, width="stretch")
        download_visible.button("Download visible", disabled=True, width="stretch")

footer = 'Sources: CelesTrak · Skyfield · Open-Meteo. Public orbital elements and weather data; no API keys required.<br>'
if orbital_data_notice:
    footer += 'Not real-time: positions use the latest available orbital elements; some groups may rely on cached data or be temporarily unavailable from CelesTrak.'
else:
    footer += 'Not real-time: satellite positions are calculated from the latest available orbital elements, and source data may be cached.'
if apod:
    footer += f'<br>Background: NASA Astronomy Picture of the Day — <a href="{escape(apod["permalink"], quote=True)}" target="_blank" rel="noopener noreferrer">{escape(apod["title"])}</a> · Image credit: {escape(apod["credit"])}'
st.markdown(f'<div class="sky-footer">{footer}</div>', unsafe_allow_html=True)
