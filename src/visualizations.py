"""Plotly figures for What's orbiting?."""

import math
import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from plotly.subplots import make_subplots
from src.orbital_data import DISPLAY_GROUP_NAMES

PALETTE = {
    "Space stations": "#f59e0b", "Galileo": "#06b6d4", "GPS": "#c2c522", "Starlink (sample)": "#a78bfa",
    "Earth observation": "#3b82f6", "Weather satellites": "#ffe819", "Space & Earth science": "#ec4899",
    "Synthetic Aperture Radar (SAR)": "#f97316", "Planet Labs": "#ef4444", "Spire Global": "#14b8a6",
    "Eutelsat OneWeb": "#8b5cf6", "Amazon Leo": "#09775c", "Eutelsat Group": "#84cc16", "SES": "#fb7185",
}
BG = "#11161f"

def _display_groups(df):
    result = df.copy()
    result["Group"] = result["Group"].map(DISPLAY_GROUP_NAMES).fillna(result["Group"])
    return result

def empty_fig(message="No satellites match this filter"):
    fig = go.Figure()
    fig.update_layout(template="plotly_dark", paper_bgcolor=BG, plot_bgcolor=BG, xaxis={"visible": False}, yaxis={"visible": False}, annotations=[{"text": message, "xref": "paper", "yref": "paper", "showarrow": False, "font": {"color": "#94a3b8", "size": 14}}])
    return fig

def make_skyplot(df, min_elev=0):
    if df.empty: return empty_fig("No satellites are above the minimum elevation")
    df = _display_groups(df)
    fig = px.scatter_polar(df, r="Elevation (°)", theta="Azimuth (°)", color="Group", hover_name="Name", hover_data={"Altitude (km)": True, "Speed (km/s)": True, "Distance (km)": True}, color_discrete_map=PALETTE)
    fig.update_traces(marker={"size": 10, "line": {"width": .6, "color": "white"}})
    fig.update_layout(template="plotly_dark", paper_bgcolor=BG, polar={"bgcolor": "#0b0f17", "radialaxis": {"range": [90, 0], "tickvals": [0, 30, 60, 90], "title": "Elevation · °"}, "angularaxis": {"direction": "clockwise", "rotation": 90, "tickvals": [0, 90, 180, 270], "ticktext": ["N", "E", "S", "W"]}}, margin={"l": 30, "r": 190, "t": 18, "b": 30}, legend={"orientation": "v", "x": 1.02, "y": .5, "xanchor": "left", "yanchor": "middle", "font": {"size": 13}}, annotations=[{"text": f"{len(df)} visible satellites", "xref": "paper", "yref": "paper", "x": .015, "y": .98, "xanchor": "left", "yanchor": "top", "showarrow": False, "font": {"color": "#67e8f9", "size": 13}}])
    return fig

def make_visible_bars(df):
    if df.empty: return empty_fig()
    df = _display_groups(df)
    counts = df["Group"].value_counts().rename_axis("Group").reset_index(name="Visible satellites")
    fig = px.bar(counts, x="Visible satellites", y="Group", color="Group", color_discrete_map=PALETTE, text_auto=True, orientation="h")
    fig.update_yaxes(categoryorder="total ascending")
    fig.update_layout(template="plotly_dark", paper_bgcolor=BG, plot_bgcolor=BG, showlegend=False, margin={"l": 155, "r": 15, "t": 10, "b": 40})
    return fig

def make_altitude_hist(df):
    if df.empty: return empty_fig()
    df = _display_groups(df)
    fig = px.histogram(df, x="Altitude (km)", color="Group", nbins=35, color_discrete_map=PALETTE, barmode="stack")
    max_altitude = max(float(df["Altitude (km)"].max()) * 1.04, 1)
    fig.update_layout(template="plotly_dark", paper_bgcolor=BG, plot_bgcolor=BG, showlegend=False,
                      margin={"l": 35, "r": 15, "t": 10, "b": 40},
                      xaxis={"range": [0, max_altitude]})
    regimes = [(0, 2000, "#06b6d4"), (2000, 35000, "#a78bfa"), (35000, max_altitude, "#f59e0b")]
    for lower, upper, color in regimes:
        if upper > lower:
            fig.add_vrect(x0=lower, x1=upper, fillcolor=color, opacity=.13, line_width=0, layer="below")
    for boundary in (2000, 35000):
        fig.add_vline(x=boundary, line_color="#94a3b8", line_dash="dot", line_width=1, opacity=.7)
    return fig

def make_alt_vel_scatter(df):
    if df.empty: return empty_fig()
    df = _display_groups(df)
    df["Eccentricity"] = pd.to_numeric(df["Eccentricity"], errors="coerce").fillna(0).clip(0, 1)
    inclination_column = "Inclination (°)"
    df[inclination_column] = pd.to_numeric(df[inclination_column], errors="coerce")
    band_labels = ["0–30°", "30–60°", "60–90°", ">90°"]
    df["Inclination band"] = pd.cut(df[inclination_column], bins=[-0.001, 30, 60, 90, float("inf")], labels=band_labels, include_lowest=True).astype("string").fillna("Unknown")
    symbols = {"0–30°": "circle", "30–60°": "diamond", "60–90°": "triangle-up", ">90°": "triangle-down", "Unknown": "x"}
    df["Marker symbol"] = df["Inclination band"].map(symbols).fillna("x")
    fig = go.Figure()
    for group, group_df in df.groupby("Group", sort=True):
        marker_sizes = 7 + 11 * group_df["Eccentricity"].pow(.5)
        custom = group_df[["Name", "Eccentricity", inclination_column, "Inclination band"]].astype(object).values
        fig.add_trace(go.Scatter(
            x=group_df["Altitude (km)"], y=group_df["Speed (km/s)"], mode="markers",
            name=group, showlegend=False,
            marker={"color": PALETTE.get(group, "#94a3b8"), "size": marker_sizes,
                                "symbol": group_df["Marker symbol"], "opacity": .84,
                                "line": {"width": .5, "color": "#e2e8f0"}},
            customdata=custom,
            hovertemplate=("%{customdata[0]}<br>Group: " + group + "<br>Altitude: %{x:.1f} km<br>Speed: %{y:.2f} km/s" +
                           "<br>Eccentricity: %{customdata[1]:.4f}<br>Inclination: %{customdata[2]:.1f}° (%{customdata[3]})<extra></extra>"),
        ))
    max_altitude = max(float(df["Altitude (km)"].max()) * 1.04, 1)
    fig.update_layout(template="plotly_dark", paper_bgcolor=BG, plot_bgcolor=BG, showlegend=False,
                      margin={"l": 55, "r": 15, "t": 10, "b": 50},
                      xaxis={"range": [0, max_altitude], "title": "Altitude (km)"},
                      yaxis={"title": "Speed (km/s)"})
    regimes = [(0, 2000, "#06b6d4"), (2000, 35000, "#a78bfa"), (35000, max_altitude, "#f59e0b")]
    for lower, upper, color in regimes:
        if upper > lower:
            fig.add_vrect(x0=lower, x1=upper, fillcolor=color, opacity=.13, line_width=0, layer="below")
    for boundary in (2000, 35000):
        fig.add_vline(x=boundary, line_color="#94a3b8", line_dash="dot", line_width=1, opacity=.65)
    return fig

def make_altitude_speed_panel(hist_df, scatter_df):
    """Stacked altitude counts and orbital scatter with one linked group legend."""
    hist_df = _display_groups(hist_df) if not hist_df.empty else hist_df.copy()
    scatter_df = _display_groups(scatter_df) if not scatter_df.empty else scatter_df.copy()
    for frame in (hist_df, scatter_df):
        if not frame.empty:
            frame["Altitude (km)"] = pd.to_numeric(frame["Altitude (km)"], errors="coerce")
    hist_df = hist_df[hist_df["Altitude (km)"].gt(0)] if not hist_df.empty else hist_df
    scatter_df = scatter_df[scatter_df["Altitude (km)"].gt(0)] if not scatter_df.empty else scatter_df
    groups = sorted(set(hist_df["Group"].dropna()) | set(scatter_df["Group"].dropna()))
    if not groups:
        return empty_fig()

    fig = make_subplots(rows=1, cols=2, horizontal_spacing=.13,
                        subplot_titles=("Orbital altitude distribution", "Orbital altitude and speed"))
    altitude_values = []
    if not hist_df.empty:
        altitude_values.extend(hist_df["Altitude (km)"].dropna().tolist())
    if not scatter_df.empty:
        altitude_values.extend(scatter_df["Altitude (km)"].dropna().tolist())
    min_altitude = min(altitude_values)
    max_altitude = max(altitude_values) * 1.04
    log_min = math.log10(min_altitude)
    log_max = math.log10(max_altitude)
    log_edges = np.linspace(log_min, log_max, 36)
    log_centers = (log_edges[:-1] + log_edges[1:]) / 2
    bin_width = log_edges[1] - log_edges[0]

    for group in groups:
        hist_group = hist_df[hist_df["Group"] == group]
        scatter_group = scatter_df[scatter_df["Group"] == group]
        color = PALETTE.get(group, "#94a3b8")
        fig.add_trace(go.Scatter(
            x=[None], y=[None], mode="markers", name=group, legendgroup=group, showlegend=True,
            marker={"color": color, "size": 9, "symbol": "circle"}, hoverinfo="skip",
        ), row=1, col=1)
        if not hist_group.empty:
            counts, _ = np.histogram(np.log10(hist_group["Altitude (km)"].to_numpy()), bins=log_edges)
            bin_ranges = np.column_stack((10 ** log_edges[:-1], 10 ** log_edges[1:]))
            fig.add_trace(go.Bar(
                x=log_centers, y=counts, width=bin_width * .98,
                name=group, legendgroup=group, showlegend=False,
                marker_color=color, opacity=.9, customdata=bin_ranges,
                hovertemplate=(f"{group}<br>Altitude: %{{customdata[0]:.0f}}–%{{customdata[1]:.0f}} km" +
                               "<br>Satellites: %{y}<extra></extra>"),
            ), row=1, col=1)
        if scatter_group.empty:
            continue
        eccentricity = pd.to_numeric(scatter_group["Eccentricity"], errors="coerce").fillna(0).clip(0, 1)
        inclination = pd.to_numeric(scatter_group["Inclination (°)"], errors="coerce")
        bands = pd.cut(inclination, bins=[-0.001, 30, 60, 90, float("inf")],
                       labels=["0–30°", "30–60°", "60–90°", ">90°"], include_lowest=True).astype("string").fillna("Unknown")
        symbols = {"0–30°": "circle", "30–60°": "diamond", "60–90°": "triangle-up", ">90°": "triangle-down", "Unknown": "x"}
        custom = pd.DataFrame({"Name": scatter_group["Name"], "Eccentricity": eccentricity,
                               "Inclination": inclination, "Band": bands,
                               "Altitude": scatter_group["Altitude (km)"]}).astype(object).values
        fig.add_trace(go.Scatter(
            x=np.log10(scatter_group["Altitude (km)"].to_numpy()), y=scatter_group["Speed (km/s)"], mode="markers",
            name=group, legendgroup=group, showlegend=False,
            marker={"color": color, "size": 7 + 11 * eccentricity.pow(.5), "symbol": bands.map(symbols).fillna("x"),
                    "opacity": .86, "line": {"width": .5, "color": "#e2e8f0"}},
            customdata=custom,
            hovertemplate=("%{customdata[0]}<br>Group: " + group + "<br>Altitude: %{customdata[4]:.1f} km<br>Speed: %{y:.2f} km/s" +
                           "<br>Eccentricity: %{customdata[1]:.4f}<br>Inclination orbit: %{customdata[2]:.1f}° (%{customdata[3]})<extra></extra>"),
        ), row=1, col=2)

    regimes = [(min_altitude, 2000, "#06b6d4"), (2000, 35000, "#a78bfa"), (35000, max_altitude, "#f59e0b")]
    for lower, upper, color in regimes:
        lower = max(lower, min_altitude)
        upper = min(upper, max_altitude)
        if upper > lower:
            log_lower, log_upper = math.log10(lower), math.log10(upper)
            fig.add_vrect(x0=log_lower, x1=log_upper, fillcolor=color, opacity=.13, line_width=0, layer="below", row=1, col=1)
            fig.add_vrect(x0=log_lower, x1=log_upper, fillcolor=color, opacity=.13, line_width=0, layer="below", row=1, col=2)
    for boundary in (2000, 35000):
        if min_altitude < boundary < max_altitude:
            log_boundary = math.log10(boundary)
            fig.add_vline(x=log_boundary, line_color="#94a3b8", line_dash="dot", line_width=1, opacity=.65, row=1, col=1)
            fig.add_vline(x=log_boundary, line_color="#94a3b8", line_dash="dot", line_width=1, opacity=.65, row=1, col=2)
    fig.update_layout(
        template="plotly_dark", paper_bgcolor=BG, plot_bgcolor=BG, barmode="stack",
        height=500, margin={"l": 48, "r": 20, "t": 70, "b": 100},
        legend={"orientation": "h", "x": 0, "y": -0.15, "xanchor": "left", "yanchor": "top",
                "font": {"size": 13}, "groupclick": "togglegroup", "traceorder": "grouped"},
    )
    fig.update_annotations(font={"color": "#cbd5e1", "size": 14})
    tick_altitudes = [10 ** exponent for exponent in range(math.floor(log_min), math.ceil(log_max) + 1)
                      if min_altitude <= 10 ** exponent <= max_altitude]
    if not tick_altitudes:
        tick_altitudes = [math.sqrt(min_altitude * max_altitude)]
    tickvals = [math.log10(value) for value in tick_altitudes]
    ticktext = [f"{value / 1000:g}k" if value >= 1000 else f"{value:g}" for value in tick_altitudes]
    fig.update_xaxes(range=[log_min, log_max], tickvals=tickvals, ticktext=ticktext,
                     title_text="Altitude (km)", gridcolor="#263244")
    fig.update_yaxes(title_text="Count", gridcolor="#263244", row=1, col=1)
    fig.update_yaxes(title_text="Speed (km/s)", gridcolor="#263244", row=1, col=2)
    return fig

def make_regime_donut(df):
    if df.empty: return empty_fig()
    counts = df["Regime"].value_counts().rename_axis("Regime").reset_index(name="Satellites")
    short_labels = {"LEO (<2,000 km)": "LEO", "MEO (2,000–35,000 km)": "MEO", "GEO (>35,000 km)": "GEO"}
    orbit_names = {"LEO": "Low Earth Orbit", "MEO": "Medium Earth Orbit", "GEO": "Geostationary Orbit"}
    orbit_ranges = {"LEO": "<2,000 km", "MEO": "2,000–35,000 km", "GEO": ">35,000 km"}
    counts["Orbit"] = counts["Regime"].map(short_labels).fillna(counts["Regime"])
    counts["Orbit name"] = counts["Orbit"].map(orbit_names).fillna(counts["Orbit"])
    counts["Altitude range"] = counts["Orbit"].map(orbit_ranges).fillna("")
    orbit_colors = {"LEO": "#06b6d4", "MEO": "#a78bfa", "GEO": "#f59e0b"}
    hover_labels = [f"{name} ({orbit}): {altitude_range}" for name, orbit, altitude_range in zip(counts["Orbit name"], counts["Orbit"], counts["Altitude range"])]
    total = counts["Satellites"].sum()
    text_positions = ["outside" if value / total < .06 else "inside" for value in counts["Satellites"]]
    fig = go.Figure(go.Pie(
        labels=counts["Orbit"], values=counts["Satellites"], hole=.34,
        marker={"colors": counts["Orbit"].map(orbit_colors).fillna("#94a3b8")},
        text=hover_labels,
        textinfo="label+percent", textposition=text_positions, insidetextorientation="radial",
        insidetextfont={"size": 12, "color": "#0b0f17"}, outsidetextfont={"size": 12, "color": "#e2e8f0"},
        automargin=True,
        hovertemplate="<b>%{text}</b><br>%{value} satellites · %{percent}<extra></extra>",
    ))
    dominant = counts.iloc[0]
    center_label = f"{dominant['Regime'].split(' ')[0]}<br>{dominant['Satellites']} satellites" if len(counts) == 1 else f"{len(df)}<br>satellites"
    fig.update_layout(template="plotly_dark", paper_bgcolor=BG, showlegend=False, margin={"l": 22, "r": 22, "t": 12, "b": 12},
                      annotations=[{"text": center_label, "showarrow": False, "font": {"size": 15, "color": "#e2e8f0"}}])
    return fig

def make_elevation_line(df, name, min_elev):
    if df.empty: return empty_fig("Choose a satellite to view its profile")
    fig = px.line(df, x="Time (UTC)", y="Elevation (°)", title=f"Predicted elevation · {name}")
    fig.update_traces(line_color="#0dc916", line_width=2.5)
    if min_elev == 0:
        fig.add_hline(y=0, line_dash="dash", line_color="#ef4444", annotation_text="Horizon · threshold 0°", annotation_position="top right")
    else:
        fig.add_hline(y=0, line_dash="dash", line_color="#ef4444", annotation_text="Horizon", annotation_position="bottom right")
        fig.add_hline(y=min_elev, line_dash="dot", line_color="#f59e0b", annotation_text=f"Threshold {min_elev}°", annotation_position="top right")
    fig.update_layout(template="plotly_dark", paper_bgcolor=BG, plot_bgcolor=BG,
                      title_x=0.5, title_xanchor="center",
                      margin={"l": 45, "r": 15, "t": 55, "b": 40})
    return fig
