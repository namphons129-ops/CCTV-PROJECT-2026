import plotly.express as px
import streamlit as st

import config as cfg
from views._common import show


def render(f, ctx):
    hourly = f.groupby("hour")["n_vehicles"].mean().dropna()
    # district average = mean of its cameras' averages (each camera counts equally)
    dist = (f.groupby(["district_en", "camera_id"])["n_vehicles"].mean().dropna()
            .groupby("district_en").agg(avg="mean", cameras="size").sort_values("avg"))

    k = st.columns(5)
    k[0].metric("Images", f"{len(f):,}")
    k[1].metric("Cameras", f"{f['camera_id'].nunique()}")
    k[2].metric("Avg vehicles / image", f"{f['n_vehicles'].mean():.1f}")
    k[3].metric("Busiest hour", f"{int(hourly.idxmax()):02d}:00" if len(hourly) else "–")
    k[4].metric("Busiest district", dist.index[-1] if len(dist) else "–")

    c1, c2 = st.columns(2)
    with c1:
        mix = f[ctx.classes].mean().rename("avg").rename_axis("class").reset_index()
        mix["share"] = mix["avg"] / mix["avg"].sum()
        fig = px.bar(mix, x="class", y="avg", text=mix["share"].map("{:.0%}".format),
                     title="Vehicle mix (avg per image)", labels={"avg": "Avg per image", "class": ""},
                     color_discrete_sequence=[cfg.COLORS["main"]])
        show(fig, height=360)
    with c2:
        by_day = (f.groupby(["day_name", "weekend"])["n_vehicles"].mean().reset_index())
        fig = px.bar(by_day, x="day_name", y="n_vehicles", color="weekend",
                     category_orders={"day_name": cfg.DOW_ORDER},
                     color_discrete_map={"Weekday": cfg.COLORS["main"], "Weekend": cfg.COLORS["second"]},
                     title="Avg vehicles per image by day", labels={"n_vehicles": "Avg vehicles / image", "day_name": ""})
        show(fig, height=360)

    n = min(3, len(dist) // 2) or len(dist)
    xmax = float(dist["avg"].max()) * 1.18 if len(dist) else 1
    c1, c2 = st.columns(2)
    for col, part, title in [(c1, dist.tail(n).iloc[::-1], f"Busiest {n} districts"),
                             (c2, dist.head(n), f"Quietest {n} districts")]:
        part = part.reset_index()
        fig = px.bar(part, x="avg", y="district_en", orientation="h", text=part["avg"].round(1),
                     hover_data={"cameras": True}, title=title,
                     labels={"avg": "Avg vehicles / image", "district_en": "", "cameras": "Cameras"},
                     color_discrete_sequence=[cfg.COLORS["main"]], range_x=[0, xmax])
        fig.update_yaxes(autorange="reversed")
        fig.update_traces(textposition="outside", cliponaxis=False)
        with col:
            show(fig, height=260, key=f"ov_{title}")
