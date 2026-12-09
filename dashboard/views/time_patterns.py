import plotly.express as px
import streamlit as st

import config as cfg
from views._common import shade_night, show


def summary_points(f, classes) -> list[str]:
    """Short findings for the current selection. Night images are left out because they are undercounted."""
    d = f[f["light"] == "Day"]
    size = d.groupby("hour").size()
    by_hour = d.groupby("hour")["n_vehicles"].mean().dropna()
    by_hour = by_hour[size.reindex(by_hour.index) >= 30]  # skip hours with too few images
    if by_hour.empty:
        return []

    peak, low = by_hour.idxmax(), by_hour.idxmin()
    busiest = f"Busiest at {peak:02d}:00 ({by_hour[peak]:.1f} vehicles per image)"
    # second peak: busiest hour on the other side of midday, if it clearly beats midday
    midday = by_hour.loc[11:14]
    other = by_hour.loc[:10] if peak >= 12 else by_hour.loc[15:]
    if len(midday) and len(other) and other.max() > midday.mean() * 1.08:
        busiest += f", with a second peak at {other.idxmax():02d}:00 ({other.max():.1f})"
    points = [busiest, f"Quietest at {low:02d}:00 ({by_hour[low]:.1f})"]

    wk = d.groupby("weekend")["n_vehicles"].mean()
    if {"Weekday", "Weekend"} <= set(wk.index):
        diff = 1 - wk["Weekend"] / wk["Weekday"]
        if abs(diff) >= 0.05:
            points.append(f"Weekends are {abs(diff):.0%} {'quieter' if diff > 0 else 'busier'} than weekdays")

    if "motorcycle" in classes:
        per_hour = d.groupby("hour")[classes].sum()
        total = per_hour.to_numpy().sum()
        if total > 0:
            moto = (per_hour["motorcycle"] / per_hour.sum(axis=1)).reindex(by_hour.index)
            points.append(f"Motorcycles are {per_hour['motorcycle'].sum() / total:.0%} of vehicles, "
                          f"up to {moto.max():.0%} at {moto.idxmax():02d}:00")
    return points


def render(f, ctx):
    points = summary_points(f, ctx.classes)
    if points:
        st.markdown("**In this selection** (daytime images):\n\n" + "\n".join(f"- {p}" for p in points))
    else:
        st.caption("Not enough daytime images in this selection for a summary.")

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
