"""Plotly figures for What's orbiting?."""

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

PALETTE = {"Estaciones (ISS)": "#f59e0b", "Galileo (EU)": "#06b6d4", "GPS (US)": "#22c55e", "Starlink (muestra)": "#a78bfa"}
BG = "#11161f"

def empty_fig(message="Sin satélites para este filtro"):
    fig = go.Figure()
    fig.update_layout(template="plotly_dark", paper_bgcolor=BG, plot_bgcolor=BG, xaxis={"visible": False}, yaxis={"visible": False}, annotations=[{"text": message, "xref": "paper", "yref": "paper", "showarrow": False, "font": {"color": "#94a3b8", "size": 14}}])
    return fig

def make_skyplot(df, min_elev=0):
    if df.empty: return empty_fig("No hay satélites por encima de la elevación mínima")
    fig = px.scatter_polar(df, r="Elevación (°)", theta="Azimut (°)", color="Constelación", hover_name="Nombre", hover_data={"Altitud (km)": True, "Velocidad (km/s)": True, "Distancia (km)": True}, color_discrete_map=PALETTE)
    fig.update_traces(marker={"size": 10, "line": {"width": .6, "color": "white"}})
    fig.update_layout(template="plotly_dark", paper_bgcolor=BG, polar={"bgcolor": "#0b0f17", "radialaxis": {"range": [90, 0], "tickvals": [0, 30, 60, 90], "title": "Elevación · °"}, "angularaxis": {"direction": "clockwise", "rotation": 90, "tickvals": [0, 90, 180, 270], "ticktext": ["N", "E", "S", "O"]}}, margin={"l": 30, "r": 30, "t": 20, "b": 30}, legend={"orientation": "h", "y": -.12})
    return fig

def make_visible_bars(df):
    if df.empty: return empty_fig()
    counts = df["Constelación"].value_counts().rename_axis("Constelación").reset_index(name="Satélites visibles")
    fig = px.bar(counts, x="Constelación", y="Satélites visibles", color="Constelación", color_discrete_map=PALETTE, text_auto=True)
    fig.update_layout(template="plotly_dark", paper_bgcolor=BG, plot_bgcolor=BG, showlegend=False, margin={"l": 35, "r": 15, "t": 10, "b": 40})
    return fig

def make_altitude_hist(df):
    if df.empty: return empty_fig()
    fig = px.histogram(df, x="Altitud (km)", color="Constelación", nbins=35, color_discrete_map=PALETTE, barmode="stack")
    fig.update_layout(template="plotly_dark", paper_bgcolor=BG, plot_bgcolor=BG, margin={"l": 35, "r": 15, "t": 10, "b": 40})
    return fig

def make_alt_vel_scatter(df):
    if df.empty: return empty_fig()
    fig = px.scatter(df, x="Altitud (km)", y="Velocidad (km/s)", color="Constelación", hover_name="Nombre", color_discrete_map=PALETTE, opacity=.82)
    fig.update_layout(template="plotly_dark", paper_bgcolor=BG, plot_bgcolor=BG, margin={"l": 45, "r": 15, "t": 10, "b": 40})
    return fig

def make_regime_donut(df):
    if df.empty: return empty_fig()
    counts = df["Régimen"].value_counts().rename_axis("Régimen").reset_index(name="Satélites")
    fig = px.pie(counts, names="Régimen", values="Satélites", hole=.56, color_discrete_sequence=["#06b6d4", "#f59e0b", "#a78bfa"])
    dominant = counts.iloc[0]
    center_label = f"{dominant['Régimen'].split(' ')[0]}<br>{dominant['Satélites']} satélites" if len(counts) == 1 else f"{len(df)}<br>satélites"
    fig.update_traces(textinfo="percent", hovertemplate="%{label}<br>%{value} satélites (%{percent})<extra></extra>")
    fig.update_layout(template="plotly_dark", paper_bgcolor=BG, margin={"l": 15, "r": 15, "t": 10, "b": 15},
                      annotations=[{"text": center_label, "showarrow": False, "font": {"size": 15, "color": "#e2e8f0"}}])
    return fig

def make_elevation_line(df, name, min_elev):
    if df.empty: return empty_fig("Selecciona un satélite para ver su perfil")
    fig = px.line(df, x="Tiempo (UTC)", y="Elevación (°)", title=f"Elevación prevista · {name}")
    fig.update_traces(line_color="#06b6d4", line_width=2.5)
    fig.add_hline(y=0, line_dash="dash", line_color="#ef4444", annotation_text="Horizonte")
    fig.add_hline(y=min_elev, line_dash="dot", line_color="#f59e0b", annotation_text=f"Umbral {min_elev}°")
    fig.update_layout(template="plotly_dark", paper_bgcolor=BG, plot_bgcolor=BG, margin={"l": 45, "r": 15, "t": 40, "b": 40})
    return fig
