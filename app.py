"""What’s Orbiting? · Track satellites above any location, in a Dash dashboard."""

from datetime import datetime, timezone
from io import BytesIO, StringIO

import dash
from dash import ALL, Input, Output, State, ctx, dash_table, dcc, html
import dash_bootstrap_components as dbc
import pandas as pd
import requests
import re
from html import unescape

from src.orbital_data import CITIES, CELESTRAK_URLS, DISPLAY_GROUP_NAMES, TLE_WARNINGS, compute_elevation_curve, compute_snapshot, get_sky_conditions, load_tle_texts
from src.visualizations import PALETTE, make_alt_vel_scatter, make_altitude_hist, make_elevation_line, make_regime_donut, make_skyplot, make_visible_bars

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
        dbc.Col([html.Label("Observer location", className="sky-label"), dcc.Dropdown(id="city", options=[{"label": f"{name.split(' (')[1][:-1]}, {name.split(' (')[0]}", "value": name} for name in CITIES], value="Finland (Helsinki)", placeholder="Search city or country…", searchable=True, clearable=False)], md=3),
        dbc.Col([
            html.Label("Constellations / groups", className="sky-label"),
            dbc.Checklist(id="select-all-groups", options=[{"label": "Select all groups", "value": "all"}], value=["all"], switch=True, className="mb-2"),
            dcc.Dropdown(id="groups", options=[{"label": DISPLAY_GROUP_NAMES.get(name, name), "value": name} for name in CELESTRAK_URLS], value=list(CELESTRAK_URLS), multi=True),
        ], md=4),
        dbc.Col([html.Label("Minimum elevation", className="sky-label"), dcc.Slider(id="min-elevation", min=0, max=45, step=1, value=10, marks={0: "0°", 10: "10°", 20: "20°", 30: "30°", 45: "45°"})], md=3),
        dbc.Col([html.Label("Actions", className="sky-label"), dbc.Button("Refresh", id="refresh", color="info", outline=True, className="w-100")], md=2),
    ], className="sky-card mb-3 g-3 align-items-center"),
    dbc.Row([
        dbc.Col(html.Div([html.Div(label, className="sky-kpi-label"), html.Div(id=ident, className="sky-kpi-value")], className="sky-card text-center"), md=responsive)
        for label, ident, responsive in [("Satellites analyzed", "kpi-total", 2), ("Skyplot total", "kpi-visible", 2), ("Maximum elevation", "kpi-max-elevation", 3), ("Average speed", "kpi-speed", 3), ("Cloud cover", "kpi-clouds", 2)]
    ], className="mb-3 g-3"),
    dbc.Row([dbc.Col([
        html.Div([
            html.Div([
                html.Div("Sky Plot · position above the horizon", className="sky-card-title mb-0"),
                dbc.Button("Reset view", id="skyplot-home", color="secondary", outline=True, size="sm", title="Reset skyplot view"),
            ], className="skyplot-heading"),
            dcc.Graph(id="skyplot", style={"height": "500px"}, config={"displaylogo": False}),
            html.Div([
            html.Strong("How to read it: "),
            "each point is a satellite. The direction around the circle is its azimuth: N at the top, E to the right, S at the bottom, and W to the left. ",
            "Distance from the center represents elevation: the edge is 0° (horizon) and the center is 90° (overhead). ",
            "Color identifies the group; hover over a point to see its name and data.",
            ], className="sky-chart-help"),
        ], className="sky-card"),
    ], md=7), dbc.Col(chart_card("Visible satellites by group", "visible-bars", "500px"), md=5)], className="mb-3 g-3"),
    dbc.Row([dbc.Col(html.Div(dbc.Row([
        dbc.Col([
            html.Div("Orbital altitude distribution", className="sky-card-title"),
            dcc.Graph(id="altitude-hist", style={"height": "360px"}, config={"displaylogo": False}),
        ], md=4),
        dbc.Col([
            html.Div("Orbital altitude and speed", className="sky-card-title"),
            html.Div([
                html.Div([
                    html.Label("Filter eccentricity (point size)", className="scatter-filter-label"),
                    dcc.RangeSlider(id="eccentricity-filter", min=0, max=1, step=0.05, value=[0, 1], marks={0: "0", 0.5: "0.5", 1: "1"}, tooltip={"placement": "bottom", "always": True}),
                ], className="scatter-eccentricity-filter"),
                html.Div([
                    html.Label("Filter orbital inclination (point shape)", className="scatter-filter-label"),
                    dcc.Checklist(
                        id="inclination-filter",
                        options=[
                            {"label": "0–30°", "value": "low"},
                            {"label": "30–60°", "value": "medium"},
                            {"label": "60–90°", "value": "high"},
                            {"label": ">90°", "value": "retrograde"},
                            {"label": "Unknown", "value": "unknown"},
                        ],
                        value=["low", "medium", "high", "retrograde", "unknown"],
                        inline=True,
                        className="scatter-inclination-options",
                    ),
                ], className="scatter-inclination-filter"),
            ], className="scatter-filters"),
            dcc.Graph(id="alt-vel", style={"height": "340px"}, config={"displaylogo": False}),
        ], md=5),
        dbc.Col(html.Div(id="shared-group-legend", className="shared-group-legend"), md=3, className="shared-group-legend-column"),
    ], className="g-2 align-items-center orbital-comparison-row"), className="sky-card h-100"), md=9),
        dbc.Col(chart_card("Orbital regime breakdown", "regime-donut"), md=3)], className="mb-3 g-3"),
    dbc.Row([dbc.Col([
        html.Div("Elevation profile · next 2 hours", className="sky-card-title"),
        dcc.Dropdown(id="satellite-group", placeholder="Choose an orbital group", clearable=False, className="mb-2"),
        dcc.Dropdown(id="satellite", placeholder="Choose a satellite", clearable=False),
        dcc.Graph(id="elevation-line", style={"height": "390px"}, config={"displaylogo": False}),
    ], className="sky-card"),], className="mb-3 g-3"),
    html.Details([html.Summary("Satellites above the threshold", id="satellite-table-title"), html.Div(id="satellite-table", className="pt-3")], className="sky-card mb-4 satellite-list"),
    html.Div([
        html.Span("Export snapshot: ", className="me-2"),
        dbc.Button("Download all", id="export-all", color="info", outline=True, size="sm", className="me-2"),
        dbc.Button("Download visible", id="export-visible", color="info", outline=True, size="sm"),
    ], className="sky-card mb-4"),
    dcc.Store(id="snapshot-data"),
    dcc.Store(id="group-filter-state"),
    dcc.Store(id="skyplot-reset-result"),
    dcc.Download(id="snapshot-download"),
    html.Footer([
        html.Div("Sources: CelesTrak · Skyfield · Open-Meteo. Public orbital elements and weather data; no API keys required."),
        html.Div("Not real-time data: satellite positions are calculated from the latest available orbital elements, and source data may be cached."),
        html.Div(id="apod-credit", className="apod-credit"),
    ], className="sky-footer py-3"),
    ], fluid=True, className="px-4 px-lg-5 app-content")
])

app.clientside_callback(
    """function(n_clicks) {
        if (!n_clicks) return window.dash_clientside.no_update;
        const container = document.getElementById('skyplot');
        const plot = container && container.querySelector('.js-plotly-plot');
        if (plot && window.Plotly) {
            window.Plotly.relayout(plot, {
                'polar.radialaxis.range': [90, 0],
                'polar.angularaxis.rotation': 90,
                'polar.angularaxis.direction': 'clockwise'
            });
        }
        return n_clicks;
    }""",
    Output("skyplot-reset-result", "data"),
    Input("skyplot-home", "n_clicks"),
    prevent_initial_call=True,
)

@app.callback(
    Output("updated-label", "children"), Output("status-alert", "children"), Output("status-alert", "color"), Output("status-alert", "is_open"),
    Output("groups", "value"), Output("select-all-groups", "value"),
    Output("apod-background", "style"), Output("apod-credit", "children"),
    Output("kpi-total", "children"), Output("kpi-visible", "children"), Output("kpi-max-elevation", "children"), Output("kpi-speed", "children"), Output("kpi-clouds", "children"),
    Output("skyplot", "figure"), Output("visible-bars", "figure"), Output("regime-donut", "figure"),
    Output("satellite-group", "options"), Output("satellite-group", "value"),
    Output("satellite", "options"), Output("satellite", "value"), Output("elevation-line", "figure"), Output("satellite-table", "children"), Output("snapshot-data", "data"),
    Input("city", "value"), Input("groups", "value"), Input("select-all-groups", "value"), Input("min-elevation", "value"), Input("refresh", "n_clicks"), Input("satellite-group", "value"), Input("satellite", "value"),
)
def update_dashboard(city_name, selected_groups, select_all_value, min_elev, refresh_clicks, selected_sat_group, selected_satellite):
    del refresh_clicks
    apod = get_apod_image()
    apod_style = {"backgroundImage": f"linear-gradient(rgba(7, 11, 18, .66), rgba(7, 11, 18, .82)), url('{apod['url']}')"} if apod else {}
    apod_credit = ["Background: NASA APOD — ", html.A(apod["title"], href=apod["permalink"], target="_blank", rel="noopener noreferrer"), f" · Credit: {apod['credit']}"] if apod else ""
    lat, lon = CITIES[city_name]
    if ctx.triggered_id == "select-all-groups":
        selected_groups = list(CELESTRAK_URLS) if "all" in (select_all_value or []) else []
    else:
        selected_groups = selected_groups or []
    select_all_value = ["all"] if len(selected_groups) == len(CELESTRAK_URLS) else []
    if not selected_groups:
        empty = make_skyplot(pd.DataFrame(), min_elev)
        return "", "Select at least one orbital group.", "warning", True, selected_groups, select_all_value, apod_style, apod_credit, "0", "0", "—", "—", "N/A", empty, empty, empty, [], None, [], None, empty, "No data.", None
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
    status_priority = None
    priority_rank = {"success": 0, "info": 1, "warning": 2, "danger": 3}

    def add_status(message, priority):
        nonlocal status_priority
        status_messages.append(message)
        if status_priority is None or priority_rank[priority] > priority_rank[status_priority]:
            status_priority = priority

    if error:
        add_status(f"Orbital data error: {error}", "danger")
    if unavailable_groups:
        details = " | ".join(f"{DISPLAY_GROUP_NAMES.get(group, group)}: {TLE_WARNINGS.get(group, 'no response available')}" for group in unavailable_groups)
        add_status("CelesTrak could not load some groups. " + details, "warning")
    other_warnings = {group: message for group, message in TLE_WARNINGS.items() if group not in unavailable_groups}
    if other_warnings:
        details = " | ".join(f"{DISPLAY_GROUP_NAMES.get(group, group)}: {message}" for group, message in other_warnings.items())
        add_status("Using available orbital data. " + details, "warning")
    if sky["cloud_cover"] is None:
        add_status("Weather conditions are temporarily unavailable.", "warning")
    elif sky["is_day"]:
        if sky["cloud_cover"] >= 70:
            add_status(f"Daylight and very cloudy skies ({sky['cloud_cover']}% cloud cover) make satellite spotting unlikely in {city_name}.", "danger")
        elif sky["cloud_cover"] >= 30:
            add_status(f"Daylight and cloudy skies ({sky['cloud_cover']}% cloud cover) make satellite spotting unlikely in {city_name}.", "warning")
        else:
            add_status(f"Daylight makes satellite spotting unlikely in {city_name} ({sky['cloud_cover']}% cloud cover).", "info")
    elif sky["cloud_cover"] < 30:
        add_status(f"Suitable for visual observation · night and clear skies ({sky['cloud_cover']}% cloud cover).", "success")
    elif sky["cloud_cover"] < 70:
        add_status(f"Partial viewing conditions · night with scattered clouds ({sky['cloud_cover']}%).", "warning")
    else:
        add_status(f"Very cloudy skies · {sky['cloud_cover']}% cloud cover in {city_name}.", "danger")
    status = " · ".join(status_messages)
    color = status_priority or "info"
    sat_group_options = []
    sat_group_value = None
    sat_options = []
    sat_value = None
    curve = make_elevation_line(pd.DataFrame(), "", min_elev)
    if not df_all.empty:
        available_sat_groups = sorted(df_all["Group"].unique())
        sat_group_options = [{"label": DISPLAY_GROUP_NAMES.get(group, group), "value": group} for group in available_sat_groups]
        sat_group_value = selected_sat_group if selected_sat_group in available_sat_groups else available_sat_groups[0]
        group_satellites = df_all[df_all["Group"] == sat_group_value].sort_values("Elevation (°)", ascending=False)
        sat_options = [{"label": f"{r['Name']} ({r['Elevation (°)']:.1f}°)", "value": f"{r['Group']}::{r['Name']}"} for _, r in group_satellites.iterrows()]
        valid_values = {item["value"] for item in sat_options}
        sat_value = selected_satellite if selected_satellite in valid_values else sat_options[0]["value"]
        group, name = sat_value.split("::", 1)
        curve_df = compute_elevation_curve(tle_texts, name, group, lat, lon)
        curve = make_elevation_line(curve_df, name, min_elev)
    table_data = visible[["Name", "Group", "Azimuth (°)", "Elevation (°)", "Distance (km)", "Altitude (km)", "Speed (km/s)", "Regime"]].copy()
    table_data["Group"] = table_data["Group"].map(DISPLAY_GROUP_NAMES).fillna(table_data["Group"])
    if table_data.empty:
        table = html.Div("No satellites are above the minimum elevation right now.", className="text-muted")
    else:
        table_columns = ["Name", "Azimuth (°)", "Elevation (°)", "Distance (km)", "Altitude (km)", "Speed (km/s)", "Regime"]
        table = html.Div([
            html.Details([
                html.Summary(f"{group_name} · {len(group_rows)} satellite" if len(group_rows) == 1 else f"{group_name} · {len(group_rows)} satellites"),
                dash_table.DataTable(
                    columns=[{"name": column, "id": column} for column in table_columns],
                    data=group_rows[table_columns].to_dict("records"),
                    sort_action="native", sort_mode="multi",
                    style_table={"overflowX": "auto", "minWidth": "100%"},
                    style_header={"backgroundColor": "#1e293b", "color": "#67e8f9", "fontWeight": "600", "border": "1px solid #263244"},
                    style_cell={"backgroundColor": "#11161f", "color": "#e2e8f0", "border": "1px solid #202b3a", "padding": "9px 10px", "fontFamily": "inherit", "fontSize": "0.82rem", "textAlign": "left", "minWidth": "105px", "maxWidth": "260px", "whiteSpace": "normal"},
                    style_data_conditional=[{"if": {"row_index": "odd"}, "backgroundColor": "#151c27"}],
                ),
            ], className="satellite-group-section")
            for group_name, group_rows in table_data.groupby("Group", sort=True)
        ], className="satellite-groups")
    return (datetime.now(timezone.utc).strftime("UTC · %d/%m/%Y %H:%M"), status, color, True, selected_groups, select_all_value, apod_style, apod_credit,
        str(len(df_all)), str(len(visible)), max_elev, mean_speed, clouds,
        make_skyplot(visible, min_elev), make_visible_bars(visible), make_regime_donut(df_all),
        sat_group_options, sat_group_value, sat_options, sat_value, curve, table, df_all.to_json(orient="split", date_format="iso"))

@app.callback(
    Output("shared-group-legend", "children"),
    Input("snapshot-data", "data"), Input("group-filter-state", "data"),
)
def update_shared_group_legend(snapshot_json, selected_groups):
    if not snapshot_json:
        return []
    snapshot = pd.read_json(StringIO(snapshot_json), orient="split")
    groups = sorted(snapshot["Group"].dropna().unique())
    active = set(groups) if selected_groups is None else set(selected_groups) & set(groups)
    return [
        html.Button([
            html.Span(className="shared-group-legend-swatch", style={"backgroundColor": PALETTE.get(DISPLAY_GROUP_NAMES.get(group, group), "#94a3b8")}),
            html.Span(DISPLAY_GROUP_NAMES.get(group, group)),
        ], id={"type": "shared-group-filter-item", "index": group}, n_clicks=0, type="button",
           className="shared-group-legend-item" + (" is-inactive" if group not in active else ""),
           title=("Hide " if group in active else "Show ") + DISPLAY_GROUP_NAMES.get(group, group))
        for group in groups
    ]

@app.callback(
    Output("group-filter-state", "data"),
    Input({"type": "shared-group-filter-item", "index": ALL}, "n_clicks"),
    State("group-filter-state", "data"), State("snapshot-data", "data"),
    prevent_initial_call=True,
)
def toggle_shared_group_filter(clicks, selected_groups, snapshot_json):
    del clicks
    triggered = ctx.triggered_id
    if not isinstance(triggered, dict) or not snapshot_json or not ctx.triggered or not ctx.triggered[0].get("value"):
        return dash.no_update
    group = triggered.get("index")
    snapshot = pd.read_json(StringIO(snapshot_json), orient="split")
    available = set(snapshot["Group"].dropna().unique())
    active = available if selected_groups is None else set(selected_groups) & available
    if group in active:
        active.remove(group)
    elif group in available:
        active.add(group)
    return sorted(active)

@app.callback(
    Output("altitude-hist", "figure"), Output("alt-vel", "figure"),
    Input("snapshot-data", "data"), Input("group-filter-state", "data"),
    Input("eccentricity-filter", "value"), Input("inclination-filter", "value"),
)
def update_group_filtered_charts(snapshot_json, selected_groups, eccentricity_range, inclinations):
    if not snapshot_json:
        empty = make_altitude_hist(pd.DataFrame())
        return empty, empty
    snapshot = pd.read_json(StringIO(snapshot_json), orient="split")
    if selected_groups is not None:
        snapshot = snapshot[snapshot["Group"].isin(selected_groups)]
    histogram_data = snapshot
    scatter_data = snapshot.copy()
    if eccentricity_range and len(eccentricity_range) == 2:
        eccentricity = pd.to_numeric(scatter_data["Eccentricity"], errors="coerce")
        scatter_data = scatter_data[eccentricity.between(eccentricity_range[0], eccentricity_range[1], inclusive="both")]
    inclination_column = "Inclination (°)"
    inclination = pd.to_numeric(scatter_data[inclination_column], errors="coerce")
    selected_inclinations = set(inclinations or [])
    inclination_masks = {
        "low": inclination.between(0, 30, inclusive="both"),
        "medium": inclination.gt(30) & inclination.le(60),
        "high": inclination.gt(60) & inclination.le(90),
        "retrograde": inclination.gt(90),
        "unknown": inclination.isna(),
    }
    if selected_inclinations:
        keep = pd.Series(False, index=scatter_data.index)
        for key in selected_inclinations:
            if key in inclination_masks:
                keep |= inclination_masks[key]
        scatter_data = scatter_data[keep]
    else:
        scatter_data = scatter_data.iloc[0:0]
    return make_altitude_hist(histogram_data), make_alt_vel_scatter(scatter_data)

@app.callback(
    Output("snapshot-download", "data"),
    Input("export-all", "n_clicks"), Input("export-visible", "n_clicks"),
    State("snapshot-data", "data"), State("min-elevation", "value"),
    prevent_initial_call=True,
)
def export_snapshot(export_all_clicks, export_visible_clicks, snapshot_json, min_elev):
    del export_all_clicks, export_visible_clicks
    if not snapshot_json:
        return dash.no_update
    snapshot = pd.read_json(StringIO(snapshot_json), orient="split")
    if ctx.triggered_id == "export-visible":
        snapshot = snapshot[snapshot["Elevation (°)"] >= min_elev].copy()
    snapshot["Group"] = snapshot["Group"].map(DISPLAY_GROUP_NAMES).fillna(snapshot["Group"])
    suffix = "visible" if ctx.triggered_id == "export-visible" else "all"
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-UTC")
    field_guide = pd.DataFrame([
        ("Name / Group", "Satellite name and the display name of its CelesTrak source group."),
        ("Snapshot time / observer coordinates", "UTC calculation time and observer latitude, longitude, and assumed height (0 m)."),
        ("OMM … columns", "Every field present in CelesTrak's source OMM CSV for that satellite, including identifiers, epoch, orbital elements, and metadata."),
        ("Named orbital element columns", "Readable copies of the key OMM inputs used by Skyfield/SGP4; angles are in degrees."),
        ("Azimuth / Elevation / Distance", "Calculated at the selected observer location and current snapshot time."),
        ("Altitude / Speed / Regime", "Calculated current orbital altitude, inertial speed, and the app's LEO/MEO/GEO band."),
    ], columns=["Columns", "Meaning"])
    buffer = BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        snapshot.to_excel(writer, sheet_name="Satellite snapshot", index=False)
        field_guide.to_excel(writer, sheet_name="Field guide", index=False)
        for sheet in writer.book.worksheets:
            sheet.freeze_panes = "A2"
            sheet.auto_filter.ref = sheet.dimensions
            for cells in sheet.columns:
                width = min(max(max(len(str(cell.value or "")) for cell in cells) + 2, 12), 58)
                sheet.column_dimensions[cells[0].column_letter].width = width
    return dcc.send_bytes(buffer.getvalue(), f"whats-orbiting-{suffix}-{timestamp}.xlsx")

@app.callback(Output("satellite-table-title", "children"), Input("min-elevation", "value"))
def update_satellite_table_title(min_elev):
    return f"Satellites above the threshold ({min_elev}°)"

if __name__ == "__main__":
    app.run(debug=False, host="0.0.0.0", port=8050)
