import plotly.express as px
import streamlit as st

import config as cfg
from views._common import shade_night, show


def render(f, ctx):
    c1, c2 = st.columns(2)
    with c1:
        g = (f.groupby("rain_cat")["n_vehicles"].agg(avg="mean", images="size")
             .reindex(cfg.RAIN_LABELS).dropna(subset=["avg"]).reset_index())
        fig = px.bar(g, x="rain_cat", y="avg", text=g["avg"].round(1), hover_data=["images"],
                     title="Traffic by rain intensity",
                     labels={"avg": "Avg vehicles / image", "rain_cat": "", "images": "Images"},
                     color_discrete_sequence=[cfg.COLORS["main"]])
        show(fig, height=380)
    with c2:
        line = f.groupby(["raining", "hour"])["n_vehicles"].mean().reset_index()
        fig = px.line(line, x="hour", y="n_vehicles", color="raining", markers=True,
                      color_discrete_map={"Raining": cfg.COLORS["main"], "Dry": cfg.COLORS["second"]},
                      title="Raining vs dry, hour by hour",
                      labels={"n_vehicles": "Avg vehicles / image", "hour": "Hour of day"})
        shade_night(fig, f, ctx)
        show(fig, height=380)
    st.caption("Rain is more common at some hours than others, so the hour-by-hour chart is the "
               "fairer comparison: it compares rain vs dry at the same time of day. Rain also lowers "
               "visibility, so part of any drop in counts while raining may be the model missing vehicles.")

