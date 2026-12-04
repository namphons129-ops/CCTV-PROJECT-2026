import numpy as np
import pandas as pd
import plotly.express as px
import streamlit as st

import config as cfg
from views._common import show


def render(f, ctx):
    names = list(ctx.sources)
    if len(names) < 2:
        st.info("Only one counts file found. Add another in COUNT_SOURCES (config.py) to compare models.")
        return
    c1, c2 = st.columns(2)
    a = c1.selectbox("Model A", names, index=0, key="cmp_a")
    b = c2.selectbox("Model B", names, index=1, key="cmp_b")
    if a == b:
        st.info("Pick two different sources.")
        return

    keys = f[["path", "camera_id", "cam_label"]]
    A = keys.merge(ctx.counts_for(ctx.sources[a]), on="path", how="left")
    B = keys.merge(ctx.counts_for(ctx.sources[b]), on="path", how="left")
    cols = [c for c in [*cfg.VEHICLES, "person", "n_vehicles"] if c in A.columns and c in B.columns]

    k = st.columns(3)
    k[0].metric(f"Avg vehicles / image ({a})", f"{A['n_vehicles'].mean():.2f}")
    k[1].metric(f"Avg vehicles / image ({b})", f"{B['n_vehicles'].mean():.2f}")
    k[2].metric("Images with 0 vehicles (A vs B)",
                f"{(A['n_vehicles'] == 0).mean():.1%} vs {(B['n_vehicles'] == 0).mean():.1%}")

    c1, c2 = st.columns(2)
    with c1:
        means = (pd.DataFrame({a: A[cols].mean(), b: B[cols].mean()}).rename_axis("class").reset_index()
                 .melt(id_vars="class", var_name="model", value_name="avg"))
        fig = px.bar(means, x="class", y="avg", color="model", barmode="group",
                     title="Avg detections per image by class",
                     labels={"avg": "Avg per image", "class": ""},
                     color_discrete_sequence=[cfg.COLORS["primary"], cfg.COLORS["secondary"]])
        show(fig, height=400, key="cmp_bar")
    with c2:
        pc = pd.DataFrame({
            "A": A.groupby("cam_label")["n_vehicles"].mean(),
            "B": B.groupby("cam_label")["n_vehicles"].mean(),
        }).dropna().reset_index()
        fig = px.scatter(pc, x="B", y="A", hover_name="cam_label",
                         title="Per camera: avg vehicles / image",
                         labels={"A": a, "B": b}, color_discrete_sequence=[cfg.COLORS["primary"]])
        hi = float(np.nanmax(pc[["A", "B"]].to_numpy())) if len(pc) else 1.0
        fig.add_scatter(x=[0, hi], y=[0, hi], mode="lines", name="equal",
                        line=dict(color=cfg.COLORS["muted"], dash="dash"))
        show(fig, height=400, key="cmp_scatter")
    st.caption("Points above the dashed line are cameras where Model A finds more vehicles than Model B.")
