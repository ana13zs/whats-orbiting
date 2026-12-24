"""Plotly figures for What's orbiting?."""

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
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
    fig.update_layout(template="plotly_dark", paper_bgcolor=BG, polar={"bgcolor": "#0b0f17", "radialaxis": {"range": [90, 0], "tickvals": [0, 30, 60, 90], "title": "Elevation · °"}, "angularaxis": {"direction": "clockwise", "rotation": 90, "tickvals": [0, 90, 180, 270], "ticktext": ["N", "E", "S", "W"]}}, margin={"l": 30, "r": 190, "t": 18, "b": 30}, legend={"orientation": "v", "x": 1.02, "y": .5, "xanchor": "left", "yanchor": "middle", "font": {"size": 11}})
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
    fig.update_layout(template="plotly_dark", paper_bgcolor=BG, plot_bgcolor=BG, margin={"l": 35, "r": 15, "t": 10, "b": 40})
    return fig

def make_alt_vel_scatter(df):
    if df.empty: return empty_fig()
    df = _display_groups(df)
    fig = px.scatter(df, x="Altitude (km)", y="Speed (km/s)", color="Group", hover_name="Name", color_discrete_map=PALETTE, opacity=.82)
    fig.update_layout(template="plotly_dark", paper_bgcolor=BG, plot_bgcolor=BG, margin={"l": 45, "r": 15, "t": 10, "b": 40})
    return fig

def make_regime_donut(df):
    if df.empty: return empty_fig()
    counts = df["Regime"].value_counts().rename_axis("Regime").reset_index(name="Satellites")
    fig = px.pie(counts, names="Regime", values="Satellites", hole=.56, color_discrete_sequence=["#06b6d4", "#f59e0b", "#a78bfa"])
    dominant = counts.iloc[0]
    center_label = f"{dominant['Regime'].split(' ')[0]}<br>{dominant['Satellites']} satellites" if len(counts) == 1 else f"{len(df)}<br>satellites"
    fig.update_traces(textinfo="percent", hovertemplate="%{label}<br>%{value} satellites (%{percent})<extra></extra>")
    fig.update_layout(template="plotly_dark", paper_bgcolor=BG, margin={"l": 15, "r": 15, "t": 10, "b": 15},
                      annotations=[{"text": center_label, "showarrow": False, "font": {"size": 15, "color": "#e2e8f0"}}])
    return fig

def make_elevation_line(df, name, min_elev):
    if df.empty: return empty_fig("Choose a satellite to view its profile")
    fig = px.line(df, x="Time (UTC)", y="Elevation (°)", title=f"Predicted elevation · {name}")
    fig.update_traces(line_color="#06b6d4", line_width=2.5)
    fig.add_hline(y=0, line_dash="dash", line_color="#ef4444", annotation_text="Horizon")
    fig.add_hline(y=min_elev, line_dash="dot", line_color="#f59e0b", annotation_text=f"Threshold {min_elev}°")
    fig.update_layout(template="plotly_dark", paper_bgcolor=BG, plot_bgcolor=BG, margin={"l": 45, "r": 15, "t": 40, "b": 40})
    return fig
