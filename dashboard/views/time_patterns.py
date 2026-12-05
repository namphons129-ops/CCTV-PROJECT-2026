import plotly.express as px
import streamlit as st

import config as cfg
from views._common import shade_night, show


def render(f, ctx):
    days = [d for d in cfg.DOW_ORDER if d in set(f["day_name"])]
    heat = f.pivot_table(index="day_name", columns="hour", values="n_vehicles", aggfunc="mean").reindex(days)
    fig = px.imshow(heat, aspect="auto", color_continuous_scale=cfg.SEQ_DARK_HIGH, text_auto=".1f",
                    labels=dict(x="Hour of day", y="", color="Vehicles / image"),
                    title="Avg vehicles per image: day × hour")
    show(fig, height=380)

    c1, c2 = st.columns(2)
    with c1:
        line = f.groupby(["weekend", "hour"])["n_vehicles"].mean().reset_index()
        fig = px.line(line, x="hour", y="n_vehicles", color="weekend", markers=True,
                      color_discrete_map={"Weekday": cfg.COLORS["main"], "Weekend": cfg.COLORS["second"]},
                      title="Hourly profile: weekday vs weekend",
                      labels={"n_vehicles": "Avg vehicles / image", "hour": "Hour of day"})
        shade_night(fig, f, ctx)
        show(fig, height=380)
    with c2:
        share = st.toggle("Show as share (%)", key="mix_share")
        mix = (f.groupby("hour")[ctx.classes].mean().reset_index()
               .melt(id_vars="hour", var_name="class", value_name="avg"))
        fig = px.area(mix, x="hour", y="avg", color="class", groupnorm="percent" if share else None,
                      color_discrete_map=cfg.VEHICLE_COLORS, category_orders={"class": ctx.classes},
                      title="Vehicle mix by hour",
                      labels={"avg": "% of vehicles" if share else "Avg per image", "hour": "Hour of day"})
        shade_night(fig, f, ctx)
        show(fig, height=340)
