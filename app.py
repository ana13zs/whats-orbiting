"""What’s Orbiting? · Track satellites above any location, in a Dash dashboard."""

from datetime import datetime, timezone

import dash
from dash import Input, Output, ctx, dcc, html
import dash_bootstrap_components as dbc
import pandas as pd

from src.orbital_data import CITIES, CELESTRAK_URLS, TLE_WARNINGS, compute_elevation_curve, compute_snapshot, get_sky_conditions, load_tle_texts
from src.visualizations import make_alt_vel_scatter, make_altitude_hist, make_elevation_line, make_regime_donut, make_skyplot, make_visible_bars

app = dash.Dash(__name__, external_stylesheets=[dbc.themes.DARKLY], title="What’s Orbiting? · Orbital Intelligence")
server = app.server

def chart_card(title, graph_id, height="360px"):
    return html.Div([html.Div(title, className="sky-card-title"), dcc.Graph(id=graph_id, style={"height": height}, config={"displaylogo": False})], className="sky-card h-100")

app.layout = dbc.Container([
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
    html.Footer("Sources: CelesTrak · Skyfield · Open-Meteo. Public orbital elements and weather data; no API keys required.", className="sky-footer py-3"),
], fluid=True, className="px-4 px-lg-5")

@app.callback(
    Output("updated-label", "children"), Output("status-alert", "children"), Output("status-alert", "color"), Output("status-alert", "is_open"),
    Output("kpi-total", "children"), Output("kpi-visible", "children"), Output("kpi-max-elevation", "children"), Output("kpi-speed", "children"), Output("kpi-clouds", "children"),
    Output("skyplot", "figure"), Output("visible-bars", "figure"), Output("altitude-hist", "figure"), Output("alt-vel", "figure"), Output("regime-donut", "figure"),
    Output("satellite", "options"), Output("satellite", "value"), Output("elevation-line", "figure"), Output("satellite-table", "children"),
    Input("city", "value"), Input("groups", "value"), Input("min-elevation", "value"), Input("refresh", "n_clicks"), Input("satellite", "value"),
)
def update_dashboard(city_name, selected_groups, min_elev, refresh_clicks, selected_satellite):
    del refresh_clicks
    lat, lon = CITIES[city_name]
    selected_groups = selected_groups or []
    if not selected_groups:
        empty = make_skyplot(pd.DataFrame(), min_elev)
        return "", "Select at least one orbital group.", "warning", True, "0", "0", "—", "—", "N/A", empty, empty, empty, empty, empty, [], None, empty, "No data."
    error = ""
    weather_error = ""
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
        weather_error = str(exc)
    visible = df_all[df_all["Elevation (°)"] >= min_elev].copy()
    max_elev = f"{visible['Elevation (°)'].max():.1f}°" if not visible.empty else "—"
    mean_speed = f"{df_all['Speed (km/s)'].mean():.2f} km/s" if not df_all.empty else "—"
    clouds = f"{sky['cloud_cover']}%" if sky["cloud_cover"] is not None else "N/A"
    if error:
        status, color = error, "danger"
    elif unavailable_groups:
        details = " | ".join(f"{group}: {TLE_WARNINGS.get(group, 'no response available')}" for group in unavailable_groups)
        status = "CelesTrak could not load some groups. The others are still available. " + details
        color = "warning"
    elif TLE_WARNINGS:
        details = " | ".join(f"{group}: {message}" for group, message in TLE_WARNINGS.items())
        status, color = "Using available orbital cache. " + details, "warning"
    elif sky["cloud_cover"] is None:
        status, color = f"Could not retrieve Open-Meteo conditions; orbital data is available. {weather_error}", "warning"
    elif sky["is_day"]:
        status, color = f"Not suitable for visual observation right now · daytime in {city_name} ({sky['cloud_cover']}% cloud cover).", "info"
    elif sky["cloud_cover"] < 30:
        status, color = f"Suitable for visual observation · night and clear skies ({sky['cloud_cover']}% cloud cover).", "success"
    elif sky["cloud_cover"] < 70:
        status, color = f"Partial viewing conditions · night with scattered clouds ({sky['cloud_cover']}%).", "warning"
    else:
        status, color = f"Very cloudy skies · {sky['cloud_cover']}% cloud cover in {city_name}.", "danger"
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
    return (datetime.now(timezone.utc).strftime("UTC · %d/%m/%Y %H:%M"), status, color, True,
        str(len(df_all)), str(len(visible)), max_elev, mean_speed, clouds,
        make_skyplot(visible, min_elev), make_visible_bars(visible), make_altitude_hist(df_all), make_alt_vel_scatter(df_all), make_regime_donut(df_all),
        sat_options, sat_value, curve, table)

if __name__ == "__main__":
    app.run(debug=False, host="0.0.0.0", port=8050)
