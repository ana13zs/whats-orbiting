"""What’s Orbiting? · Track satellites above any location, in a Dash dashboard."""

from datetime import datetime, timezone

import dash
from dash import Input, Output, ctx, dcc, html
import dash_bootstrap_components as dbc
import pandas as pd
import requests
import re
from html import unescape

from src.orbital_data import CITIES, CELESTRAK_URLS, TLE_WARNINGS, compute_elevation_curve, compute_snapshot, get_sky_conditions, load_tle_texts
from src.visualizations import make_alt_vel_scatter, make_altitude_hist, make_elevation_line, make_regime_donut, make_skyplot, make_visible_bars

app = dash.Dash(__name__, external_stylesheets=[dbc.themes.DARKLY], title="What’s Orbiting? · Orbital Intelligence")
server = app.server
_APOD_CACHE = {"checked_at": None, "image": None}

def get_apod_image():
    """Return today's NASA APOD image metadata, cached for one day."""
    now = datetime.now(timezone.utc)
    checked_at = _APOD_CACHE["checked_at"]
    if checked_at and (now - checked_at).total_seconds() < 86400:
        return _APOD_CACHE["image"]
    try:
        response = requests.get(
            "https://science.nasa.gov/wp-json/wp/v2/apod-basic",
            timeout=10,
        )
        response.raise_for_status()
        data = response.json()
        item = data[0] if isinstance(data, list) else data
        image_url = item.get("hdurl") or item.get("image_url")
        if item.get("media_type") == "image" and image_url:
            raw_credit = item.get("copyright") or item.get("credit") or "NASA"
            clean_credit = unescape(re.sub(r"<[^>]*>", " ", raw_credit))
            clean_credit = " ".join(clean_credit.split())
            image = {"url": image_url, "title": item.get("title", "Astronomy Picture of the Day"), "credit": clean_credit, "permalink": item.get("permalink") or "https://science.nasa.gov/solar-system/astronomy-picture-of-the-day/"}
        else:
            image = None
        _APOD_CACHE.update({"checked_at": now, "image": image})
        return image
    except (requests.RequestException, ValueError, KeyError, TypeError) as exc:
        app.logger.info("NASA APOD is unavailable; using the starfield background: %s", exc)
        _APOD_CACHE.update({"checked_at": now, "image": None})
        return None

def chart_card(title, graph_id, height="360px"):
    return html.Div([html.Div(title, className="sky-card-title"), dcc.Graph(id=graph_id, style={"height": height}, config={"displaylogo": False})], className="sky-card h-100")

app.layout = html.Div([
    html.Div(id="apod-background", className="apod-background"),
    dbc.Container([
    dbc.Row([
        dbc.Col([html.Div("What's orbiting?", className="sky-brand"), html.Div("LIVE SKY VIEW · Track satellites above any location", className="sky-subtitle")], md=8),
        dbc.Col(html.Div(id="updated-label", className="sky-updated"), md=4),
    ], className="sky-header align-items-center py-4 mb-3"),
    dbc.Alert(id="status-alert", is_open=False, className="mb-3"),
    dbc.Row([
        dbc.Col([html.Label("Observer location", className="sky-label"), dcc.Dropdown(id="city", options=[{"label": name, "value": name} for name in CITIES], value="Finland (Helsinki)", clearable=False)], md=3),
        dbc.Col([html.Label("Constellations / groups", className="sky-label"), dcc.Dropdown(id="groups", options=[{"label": name, "value": name} for name in CELESTRAK_URLS], value=list(CELESTRAK_URLS), multi=True)], md=4),
        dbc.Col([html.Label("Minimum elevation", className="sky-label"), dcc.Slider(id="min-elevation", min=0, max=45, step=1, value=10, marks={0: "0°", 10: "10°", 20: "20°", 30: "30°", 45: "45°"})], md=3),
        dbc.Col([html.Label("Actions", className="sky-label"), dbc.Button("Refresh", id="refresh", color="info", outline=True, className="w-100")], md=2),
    ], className="sky-card mb-3 g-3 align-items-center"),
    dbc.Row([
        dbc.Col(html.Div([html.Div(label, className="sky-kpi-label"), html.Div(id=ident, className="sky-kpi-value")], className="sky-card text-center"), md=responsive)
        for label, ident, responsive in [("Satellites analyzed", "kpi-total", 2), ("Above threshold", "kpi-visible", 2), ("Maximum elevation", "kpi-max-elevation", 3), ("Average speed", "kpi-speed", 3), ("Cloud cover", "kpi-clouds", 2)]
    ], className="mb-3 g-3"),
    dbc.Row([dbc.Col([
        chart_card("Sky Plot · position above the horizon", "skyplot", "500px"),
        html.Div([
            html.Strong("How to read it: "),
            "each point is a satellite. The direction around the circle is its azimuth: N at the top, E to the right, S at the bottom, and W to the left. ",
            "Distance from the center represents elevation: the edge is 0° (horizon) and the center is 90° (overhead). ",
            "Color identifies the group; hover over a point to see its name and data.",
        ], className="sky-chart-help"),
    ], md=7), dbc.Col(chart_card("Visible satellites by group", "visible-bars", "500px"), md=5)], className="mb-3 g-3"),
    dbc.Row([dbc.Col(chart_card("Orbital altitude distribution", "altitude-hist"), md=4), dbc.Col(chart_card("Orbital altitude and speed", "alt-vel"), md=4), dbc.Col(chart_card("Orbital regime breakdown", "regime-donut"), md=4)], className="mb-3 g-3"),
    dbc.Row([dbc.Col([
        html.Div("Elevation profile · next 2 hours", className="sky-card-title"),
        dcc.Dropdown(id="satellite", placeholder="Choose a satellite to view its path", clearable=False),
        dcc.Graph(id="elevation-line", style={"height": "390px"}, config={"displaylogo": False}),
    ], className="sky-card"),], className="mb-3 g-3"),
    html.Details([html.Summary("Satellites above the threshold"), html.Div(id="satellite-table", className="pt-3")], className="sky-card mb-4"),
    html.Footer([
        html.Div("Sources: CelesTrak · Skyfield · Open-Meteo. Public orbital elements and weather data; no API keys required."),
        html.Div(id="apod-credit", className="apod-credit"),
    ], className="sky-footer py-3"),
    ], fluid=True, className="px-4 px-lg-5 app-content")
])

@app.callback(
    Output("updated-label", "children"), Output("status-alert", "children"), Output("status-alert", "color"), Output("status-alert", "is_open"),
    Output("apod-background", "style"), Output("apod-credit", "children"),
    Output("kpi-total", "children"), Output("kpi-visible", "children"), Output("kpi-max-elevation", "children"), Output("kpi-speed", "children"), Output("kpi-clouds", "children"),
    Output("skyplot", "figure"), Output("visible-bars", "figure"), Output("altitude-hist", "figure"), Output("alt-vel", "figure"), Output("regime-donut", "figure"),
    Output("satellite", "options"), Output("satellite", "value"), Output("elevation-line", "figure"), Output("satellite-table", "children"),
    Input("city", "value"), Input("groups", "value"), Input("min-elevation", "value"), Input("refresh", "n_clicks"), Input("satellite", "value"),
)
def update_dashboard(city_name, selected_groups, min_elev, refresh_clicks, selected_satellite):
    del refresh_clicks
    apod = get_apod_image()
    apod_style = {"backgroundImage": f"linear-gradient(rgba(7, 11, 18, .66), rgba(7, 11, 18, .82)), url('{apod['url']}')"} if apod else {}
    apod_credit = ["Background: NASA APOD — ", html.A(apod["title"], href=apod["permalink"], target="_blank", rel="noopener noreferrer"), f" · Credit: {apod['credit']}"] if apod else ""
    lat, lon = CITIES[city_name]
    selected_groups = selected_groups or []
    if not selected_groups:
        empty = make_skyplot(pd.DataFrame(), min_elev)
        return "", "Select at least one orbital group.", "warning", True, apod_style, apod_credit, "0", "0", "—", "—", "N/A", empty, empty, empty, empty, empty, [], None, empty, "No data."
    error = ""
    sky = {"cloud_cover": None, "is_day": None}
    try:
        tle_texts = load_tle_texts(tuple(sorted(selected_groups)), refresh=(ctx.triggered_id == "refresh"))
        df_all = compute_snapshot(tle_texts, lat, lon)
    except Exception as exc:
        error = str(exc)
        tle_texts = {}
        df_all = pd.DataFrame(columns=["Name", "Group", "Azimuth (°)", "Elevation (°)", "Distance (km)", "Altitude (km)", "Speed (km/s)", "Regime"])
    unavailable_groups = [group for group in selected_groups if group not in tle_texts]
    try:
        sky = get_sky_conditions(lat, lon, refresh=(ctx.triggered_id == "refresh"))
    except Exception as exc:
        app.logger.warning("Could not retrieve Open-Meteo conditions: %s", exc)
    visible = df_all[df_all["Elevation (°)"] >= min_elev].copy()
    max_elev = f"{visible['Elevation (°)'].max():.1f}°" if not visible.empty else "—"
    mean_speed = f"{df_all['Speed (km/s)'].mean():.2f} km/s" if not df_all.empty else "—"
    clouds = f"{sky['cloud_cover']}%" if sky["cloud_cover"] is not None else "N/A"
    status_messages = []
    status_colors = []
    if error:
        status_messages.append(f"Orbital data error: {error}")
        status_colors.append("danger")
    if unavailable_groups:
        details = " | ".join(f"{group}: {TLE_WARNINGS.get(group, 'no response available')}" for group in unavailable_groups)
        status_messages.append("CelesTrak could not load some groups. " + details)
        status_colors.append("warning")
    other_warnings = {group: message for group, message in TLE_WARNINGS.items() if group not in unavailable_groups}
    if other_warnings:
        details = " | ".join(f"{group}: {message}" for group, message in other_warnings.items())
        status_messages.append("Using available orbital data. " + details)
        status_colors.append("warning")
    if sky["cloud_cover"] is None:
        status_messages.append("Weather conditions are temporarily unavailable.")
        status_colors.append("warning")
    elif sky["is_day"]:
        if sky["cloud_cover"] == 0:
            status_messages.append(f"Clear skies (0% cloud cover) in {city_name}, but daylight makes satellite spotting unlikely.")
        else:
            status_messages.append(f"Daylight makes satellite spotting unlikely in {city_name} ({sky['cloud_cover']}% cloud cover).")
        status_colors.append("info")
    elif sky["cloud_cover"] < 30:
        status_messages.append(f"Suitable for visual observation · night and clear skies ({sky['cloud_cover']}% cloud cover).")
        status_colors.append("success")
    elif sky["cloud_cover"] < 70:
        status_messages.append(f"Partial viewing conditions · night with scattered clouds ({sky['cloud_cover']}%).")
        status_colors.append("warning")
    else:
        status_messages.append(f"Very cloudy skies · {sky['cloud_cover']}% cloud cover in {city_name}.")
        status_colors.append("danger")
    status = " · ".join(status_messages)
    color = max(status_colors, key={"success": 0, "info": 1, "warning": 2, "danger": 3}.get) if status_colors else "info"
    sat_options = []
    sat_value = None
    curve = make_elevation_line(pd.DataFrame(), "", min_elev)
    if not df_all.empty:
        ordered = df_all.sort_values("Elevation (°)", ascending=False)
        sat_options = [{"label": f"{r['Name']} · {r['Group']} ({r['Elevation (°)']:.1f}°)", "value": f"{r['Group']}::{r['Name']}"} for _, r in ordered.iterrows()]
        valid_values = {item["value"] for item in sat_options}
        sat_value = selected_satellite if selected_satellite in valid_values else sat_options[0]["value"]
        group, name = sat_value.split("::", 1)
        curve_df = compute_elevation_curve(tle_texts, name, group, lat, lon)
        curve = make_elevation_line(curve_df, name, min_elev)
    table = dbc.Table.from_dataframe(visible.sort_values("Elevation (°)", ascending=False), striped=True, bordered=False, hover=True, size="sm", responsive=True) if not visible.empty else html.Div("No satellites are above the minimum elevation right now.", className="text-muted")
    return (datetime.now(timezone.utc).strftime("UTC · %d/%m/%Y %H:%M"), status, color, True, apod_style, apod_credit,
        str(len(df_all)), str(len(visible)), max_elev, mean_speed, clouds,
        make_skyplot(visible, min_elev), make_visible_bars(visible), make_altitude_hist(df_all), make_alt_vel_scatter(df_all), make_regime_donut(df_all),
        sat_options, sat_value, curve, table)

if __name__ == "__main__":
    app.run(debug=False, host="0.0.0.0", port=8050)
