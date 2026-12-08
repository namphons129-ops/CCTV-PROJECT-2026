import numpy as np
import pandas as pd
import plotly.express as px
import streamlit as st

import config as cfg
import data
from views._common import show

# Google-style traffic colours. Level = how busy a camera is compared with its own usual
# (percentile of that camera's hourly averages over the whole week).
LIGHT_BELOW, HEAVY_FROM = 50, 80  # percentiles
LEVELS = [(LIGHT_BELOW, "Light"), (HEAVY_FROM, "Moderate"), (101, "Heavy")]
_T = cfg.TRAFFIC
SCALE = [(0, _T["Light"]), (LIGHT_BELOW / 100, _T["Light"]), (LIGHT_BELOW / 100, _T["Moderate"]),
         (HEAVY_FROM / 100, _T["Moderate"]), (HEAVY_FROM / 100, _T["Heavy"]), (1, _T["Heavy"])]
DOT = {"Light": 7, "Moderate": 11, "Heavy": 17}  # size repeats the level for colour-blind readers


def render(f, ctx):
    mode = st.radio("Show", ["Traffic level by hour", "Weekly average"], horizontal=True, key="map_mode")
    if mode == "Traffic level by hour":
        _traffic_levels(f, ctx)
    else:
        _weekly(f, ctx)


# ---------------------------------------------------------------------------
# Traffic level by hour (animated, green / orange / red vs each camera's usual)
# ---------------------------------------------------------------------------
def _baseline(df: pd.DataFrame) -> dict:
    """Per camera: sorted array of its (date, hour) average vehicles over the whole week."""
    cells = df.groupby(["camera_id", "date", "hour"])["n_vehicles"].mean().dropna()
    return {cam: np.sort(v.to_numpy()) for cam, v in cells.groupby(level="camera_id")}


def _traffic_levels(f, ctx):
    c1, c2 = st.columns([2, 3])
    days = c1.radio("Days", ["All days", "Weekdays", "Weekend"], horizontal=True, key="map_days")
    c2.caption("Press ▶ to play the day hour by hour.\n\n"
               "- **Green / small**: quieter than usual for that camera\n"
               "- **Yellow / medium**: busier than usual\n"
               "- **Red / large**: among its busiest 20% of hours this week")
    g = f if days == "All days" else f[f["weekend"] == ("Weekday" if days == "Weekdays" else "Weekend")]
    if g.empty:
        st.info("No images for this selection.")
        return

    base = _baseline(ctx.df[ctx.df["camera_id"].isin(set(g["camera_id"]))])
    cells = (g.groupby(["camera_id", "hour"])
             .agg(avg=("n_vehicles", "mean"), images=("n_vehicles", "size")).dropna().reset_index())
    cells["pct"] = [100 * np.searchsorted(base[c], v, side="right") / len(base[c]) if c in base else np.nan
                    for c, v in zip(cells["camera_id"], cells["avg"])]
    cells["level"] = pd.cut(cells["pct"], [-1] + [t for t, _ in LEVELS], labels=[n for _, n in LEVELS],
                            right=False).astype(str)
    info = (g.drop_duplicates("camera_id")
            .set_index("camera_id")[["cam_label", "district_en", "latitude", "longitude"]])
    cells = cells.join(info, on="camera_id").dropna(subset=["latitude", "longitude", "pct"])
    cells["time"] = cells["hour"].map(lambda h: f"{int(h):02d}:00")
    cells["dot"] = cells["level"].map(DOT)
    cells = cells.sort_values(["hour", "camera_id"])

    fig = px.scatter_map(
        cells, lat="latitude", lon="longitude", color="pct", size="dot", size_max=DOT["Heavy"],
        animation_frame="time",
        hover_name="cam_label",
        hover_data={"level": True, "avg": ":.1f", "pct": ":.0f", "district_en": True,
                    "latitude": False, "longitude": False, "time": False, "dot": False},
        labels={"avg": "Avg vehicles / image", "pct": "Busier than % of its hours", "level": "Traffic",
                "district_en": "District"},
        color_continuous_scale=SCALE, range_color=[0, 100], zoom=10.3, map_style=cfg.MAP_STYLE,
        center={"lat": cells["latitude"].mean(), "lon": cells["longitude"].mean()},
    )
    fig.update_traces(marker=dict(opacity=0.9))
    fig.update_layout(coloraxis_colorbar=dict(
        title="Traffic", tickvals=[LIGHT_BELOW / 2, (LIGHT_BELOW + HEAVY_FROM) / 2, (HEAVY_FROM + 100) / 2],
        ticktext=["Light", "Moderate", "Heavy"]))
    try:  # slower playback
        btn = fig.layout.updatemenus[0].buttons[0]
        btn.args[1]["frame"]["duration"] = 900
        btn.args[1]["transition"]["duration"] = 300
    except (AttributeError, IndexError, KeyError, TypeError):
        pass
    show(fig, height=640, key="map_levels")

    share = (cells.groupby(["time", "level"]).size().unstack(fill_value=0)
             .reindex(columns=[n for _, n in LEVELS], fill_value=0))
    share = share.div(share.sum(axis=1), axis=0).mul(100).reset_index().melt(
        id_vars="time", var_name="level", value_name="pct")
    fig = px.bar(share, x="time", y="pct", color="level",
                 color_discrete_map=cfg.TRAFFIC,
                 category_orders={"level": [n for _, n in LEVELS]},
                 title="Share of cameras at each traffic level, by hour",
                 labels={"pct": "% of cameras", "time": "", "level": ""})
    show(fig, height=320, key="map_levels_share")
    st.caption("Colours compare each camera with its own week, not with other cameras, because some views always "
               "contain more cars. They show how busy the view is (vehicles in the snapshot), not speed or jams.")


# ---------------------------------------------------------------------------
# Weekly average (one dot per camera, size/colour by a metric)
# ---------------------------------------------------------------------------
def _weekly(f, ctx):
    cams = data.camera_table(f, ctx.classes).dropna(subset=["latitude", "longitude"])
    options = ["avg_vehicles"] + [f"avg_{c}" for c in ctx.classes] + \
              (["motorcycle_share"] if "motorcycle_share" in cams else []) + ["images"]
    metric = st.selectbox("Colour and size by", options, format_func=data.pretty, key="map_metric")
    cams = cams.dropna(subset=[metric])
    if cams.empty:
        st.info("No cameras with values for this metric.")
        return
    cams = cams.assign(_size=cams[metric].clip(lower=0) + cams[metric].max() * 0.08)

    fig = px.scatter_map(
        cams, lat="latitude", lon="longitude", color=metric, size="_size", size_max=22,
        hover_name="cam_label",
        hover_data={"district_en": True, "images": True, "avg_vehicles": ":.1f",
                    metric: ":.2f", "_size": False, "latitude": False, "longitude": False},
        color_continuous_scale=cfg.SEQ, zoom=10.3,
        center={"lat": cams["latitude"].mean(), "lon": cams["longitude"].mean()},
        map_style=cfg.MAP_STYLE, labels={metric: data.pretty(metric)},
    )
    show(fig, height=620, key="map_weekly")

    with st.expander("Camera table"):
        cols = ["camera_id", "cam_label", "district_en", "images", "avg_vehicles"] + \
               [c for c in cams.columns if c.startswith("avg_") and c != "avg_vehicles"]
        st.dataframe(cams.sort_values(metric, ascending=False)[cols].round(2),
                     width="stretch", hide_index=True)
