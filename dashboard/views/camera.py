import pandas as pd
import plotly.express as px
import streamlit as st

import config as cfg
from views._common import shade_night, show


def render(f, ctx):
    cams = (f[["camera_id", "cam_label"]].drop_duplicates("camera_id")
            .assign(k=lambda d: pd.to_numeric(d["camera_id"], errors="coerce")).sort_values("k"))
    choice = st.selectbox("Camera", cams["cam_label"].tolist(), key="cam_choice")
    one = f[f["cam_label"] == choice]

    means = f.groupby("camera_id")["n_vehicles"].mean().dropna().sort_values(ascending=False)
    cam_id = one["camera_id"].iloc[0]
    rank = list(means.index).index(cam_id) + 1 if cam_id in means.index else None
    avg_one, avg_all = one["n_vehicles"].mean(), f["n_vehicles"].mean()

    k = st.columns(4)
    k[0].metric("Images", f"{len(one):,}")
    k[1].metric("Avg vehicles / image", f"{avg_one:.1f}", f"{avg_one - avg_all:+.1f} vs all cameras")
    k[2].metric("Busyness rank", f"#{rank} of {len(means)}" if rank else "–")
    k[3].metric("District", str(one["district_en"].iloc[0]))

    c1, c2 = st.columns(2)
    with c1:
        prof = pd.concat([
            one.groupby("hour")["n_vehicles"].mean().rename("This camera"),
            f.groupby("hour")["n_vehicles"].mean().rename("All cameras"),
        ], axis=1).reset_index().melt(id_vars="hour", var_name="series", value_name="avg")
        fig = px.line(prof, x="hour", y="avg", color="series", markers=True, title="Hourly profile",
                      color_discrete_map={"This camera": cfg.COLORS["main"], "All cameras": cfg.COLORS["reference"]},
                      labels={"avg": "Avg vehicles / image", "hour": "Hour of day"})
        shade_night(fig, f, ctx)
        show(fig, height=360, key="cam_profile")
    with c2:
        mix = one[ctx.classes].mean().rename("avg").rename_axis("class").reset_index()
        fig = px.bar(mix, x="class", y="avg", title="Vehicle mix", labels={"avg": "Avg per image", "class": ""},
                     color_discrete_sequence=[cfg.COLORS["main"]])
        show(fig, height=360, key="cam_mix")

    # ---- sample images ----
    st.subheader("Images")
    c1, c2 = st.columns([3, 1])
    order = c1.radio("Show", ["Random", "Busiest", "Quietest"], horizontal=True, key="cam_img_order")
    if c2.button("🔀 Shuffle", key="cam_shuffle"):
        st.session_state["cam_seed"] = st.session_state.get("cam_seed", 0) + 1
    if order == "Random":
        pick = one.sample(min(8, len(one)), random_state=st.session_state.get("cam_seed", 0))
    else:
        pick = one.dropna(subset=["n_vehicles"]).sort_values("n_vehicles", ascending=(order == "Quietest")).head(8)

    cols = st.columns(4)
    for i, (_, r) in enumerate(pick.iterrows()):
        img = cfg.ROOT / str(r["path"])
        cap = f"{r['timestamp']:%a %d %b %H:%M}" if pd.notna(r["timestamp"]) else ""
        if pd.notna(r["n_vehicles"]):
            parts = [f"{int(r[c])} {c}" for c in ctx.classes if pd.notna(r[c]) and r[c] > 0]
            cap += f" · {int(r['n_vehicles'])} vehicles" + (f" ({', '.join(parts)})" if parts else "")
        with cols[i % 4]:
            if img.exists():
                st.image(str(img), caption=cap, width="stretch")
            else:
                st.caption(f"Missing file: {r['path']}")
