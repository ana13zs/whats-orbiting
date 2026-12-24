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
        dbc.Col([html.Label("Ciudad observadora", className="sky-label"), dcc.Dropdown(id="city", options=[{"label": name, "value": name} for name in CITIES], value="Finlandia (Helsinki)", clearable=False)], md=3),
        dbc.Col([html.Label("Constelaciones / grupos", className="sky-label"), dcc.Dropdown(id="groups", options=[{"label": name, "value": name} for name in CELESTRAK_URLS], value=list(CELESTRAK_URLS), multi=True)], md=4),
        dbc.Col([html.Label("Elevación mínima", className="sky-label"), dcc.Slider(id="min-elevation", min=0, max=45, step=1, value=10, marks={0: "0°", 10: "10°", 20: "20°", 30: "30°", 45: "45°"})], md=3),
        dbc.Col([html.Label("Acciones", className="sky-label"), dbc.Button("Actualizar", id="refresh", color="info", outline=True, className="w-100")], md=2),
    ], className="sky-card mb-3 g-3 align-items-center"),
    dbc.Row([
        dbc.Col(html.Div([html.Div(label, className="sky-kpi-label"), html.Div(id=ident, className="sky-kpi-value")], className="sky-card text-center"), md=responsive)
        for label, ident, responsive in [("Satélites analizados", "kpi-total", 2), ("Sobre el umbral", "kpi-visible", 2), ("Elevación máxima", "kpi-max-elevation", 3), ("Velocidad media", "kpi-speed", 3), ("Nubosidad", "kpi-clouds", 2)]
    ], className="mb-3 g-3"),
    dbc.Row([dbc.Col([
        chart_card("Sky Plot · posición sobre el horizonte", "skyplot", "500px"),
        html.Div([
            html.Strong("Cómo leerlo: "),
            "cada punto es un satélite. La dirección alrededor del círculo es su azimut: N arriba, E a la derecha, S abajo y O a la izquierda. ",
            "La distancia al centro representa la elevación: el borde es 0° (horizonte) y el centro 90° (sobre tu cabeza). ",
            "El color identifica el grupo; pasa el cursor por un punto para ver el nombre y sus datos.",
        ], className="sky-chart-help"),
    ], md=7), dbc.Col(chart_card("Satélites visibles por grupo", "visible-bars", "500px"), md=5)], className="mb-3 g-3"),
    dbc.Row([dbc.Col(chart_card("Distribución de altitud orbital", "altitude-hist"), md=4), dbc.Col(chart_card("Altitud y velocidad orbital", "alt-vel"), md=4), dbc.Col(chart_card("Reparto por régimen orbital", "regime-donut"), md=4)], className="mb-3 g-3"),
    dbc.Row([dbc.Col([
        html.Div("Perfil de elevación · próximas 2 horas", className="sky-card-title"),
        dcc.Dropdown(id="satellite", placeholder="Elige un satélite para ver su trayectoria", clearable=False),
        dcc.Graph(id="elevation-line", style={"height": "390px"}, config={"displaylogo": False}),
    ], className="sky-card"),], className="mb-3 g-3"),
    html.Details([html.Summary("Tabla de satélites sobre el umbral"), html.Div(id="satellite-table", className="pt-3")], className="sky-card mb-4"),
    html.Footer("Fuentes: CelesTrak · Skyfield · Open-Meteo. TLE orbitales y meteorología pública, sin claves API.", className="sky-footer py-3"),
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
        return "", "Selecciona al menos un grupo orbital.", "warning", True, "0", "0", "—", "—", "N/D", empty, empty, empty, empty, empty, [], None, empty, "Sin datos."
    error = ""
    weather_error = ""
    sky = {"cloud_cover": None, "is_day": None}
    try:
        tle_texts = load_tle_texts(tuple(sorted(selected_groups)), refresh=(ctx.triggered_id == "refresh"))
        df_all = compute_snapshot(tle_texts, lat, lon)
    except Exception as exc:
        error = str(exc)
        tle_texts = {}
        df_all = pd.DataFrame(columns=["Nombre", "Constelación", "Azimut (°)", "Elevación (°)", "Distancia (km)", "Altitud (km)", "Velocidad (km/s)", "Régimen"])
    unavailable_groups = [group for group in selected_groups if group not in tle_texts]
    try:
        sky = get_sky_conditions(lat, lon, refresh=(ctx.triggered_id == "refresh"))
    except Exception as exc:
        weather_error = str(exc)
    visible = df_all[df_all["Elevación (°)"] >= min_elev].copy()
    max_elev = f"{visible['Elevación (°)'].max():.1f}°" if not visible.empty else "—"
    mean_speed = f"{df_all['Velocidad (km/s)'].mean():.2f} km/s" if not df_all.empty else "—"
    clouds = f"{sky['cloud_cover']}%" if sky["cloud_cover"] is not None else "N/D"
    if error:
        status, color = error, "danger"
    elif unavailable_groups:
        details = " | ".join(f"{group}: {TLE_WARNINGS.get(group, 'sin respuesta disponible')}" for group in unavailable_groups)
        status = "CelesTrak no permitió cargar algunos grupos. Los demás siguen disponibles. " + details
        color = "warning"
    elif TLE_WARNINGS:
        details = " | ".join(f"{group}: {message}" for group, message in TLE_WARNINGS.items())
        status, color = "Se usó la caché orbital disponible. " + details, "warning"
    elif sky["cloud_cover"] is None:
        status, color = f"No se pudieron consultar las condiciones de Open-Meteo; los datos orbitales están disponibles. {weather_error}", "warning"
    elif sky["is_day"]:
        status, color = f"No apto para observación visual ahora · es de día en {city_name} ({sky['cloud_cover']}% de nubosidad).", "info"
    elif sky["cloud_cover"] < 30:
        status, color = f"Apto para observación visual · noche y cielo despejado ({sky['cloud_cover']}% de nubosidad).", "success"
    elif sky["cloud_cover"] < 70:
        status, color = f"Observación parcial · noche con nubosidad dispersa ({sky['cloud_cover']}%).", "warning"
    else:
        status, color = f"Cielo muy nuboso · {sky['cloud_cover']}% de nubosidad en {city_name}.", "danger"
    sat_options = []
    sat_value = None
    curve = make_elevation_line(pd.DataFrame(), "", min_elev)
    if not df_all.empty:
        ordered = df_all.sort_values("Elevación (°)", ascending=False)
        sat_options = [{"label": f"{r['Nombre']} · {r['Constelación']} ({r['Elevación (°)']:.1f}°)", "value": f"{r['Constelación']}::{r['Nombre']}"} for _, r in ordered.iterrows()]
        valid_values = {item["value"] for item in sat_options}
        sat_value = selected_satellite if selected_satellite in valid_values else sat_options[0]["value"]
        group, name = sat_value.split("::", 1)
        curve_df = compute_elevation_curve(tle_texts, name, group, lat, lon)
        curve = make_elevation_line(curve_df, name, min_elev)
    table = dbc.Table.from_dataframe(visible.sort_values("Elevación (°)", ascending=False), striped=True, bordered=False, hover=True, size="sm", responsive=True) if not visible.empty else html.Div("No hay satélites por encima de la elevación mínima en este momento.", className="text-muted")
    return (datetime.now(timezone.utc).strftime("UTC · %d/%m/%Y %H:%M"), status, color, True,
        str(len(df_all)), str(len(visible)), max_elev, mean_speed, clouds,
        make_skyplot(visible, min_elev), make_visible_bars(visible), make_altitude_hist(df_all), make_alt_vel_scatter(df_all), make_regime_donut(df_all),
        sat_options, sat_value, curve, table)

if __name__ == "__main__":
    app.run(debug=False, host="0.0.0.0", port=8050)
