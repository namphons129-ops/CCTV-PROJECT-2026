import pandas as pd
import plotly.express as px
import streamlit as st

import config as cfg
import data
from views._common import show

WEAK = 0.2  # |rho| below this with ~100 cameras is too weak to read anything into


def render(f, ctx):
    cams = data.camera_table(f, ctx.classes).dropna(subset=["avg_vehicles"])
    if len(cams) < 5:
        st.info("Need at least 5 cameras. Loosen the filters.")
        return
    if ctx.places is not None:
        _districts(cams, ctx.places)
    else:
        _key_finding(cams)


# ---------------------------------------------------------------------------
# 1. What's around each district
# ---------------------------------------------------------------------------
def _districts(cams, places):
    st.subheader("What's around each district")
    st.caption("Places from OpenStreetMap within 500 m of each camera, grouped by the camera's district. "
               "Districts are sorted busiest → quietest; the label shows avg vehicles per image and number of cameras.")

    dist = (cams.groupby("district_en").agg(avg=("avg_vehicles", "mean"), cameras=("camera_id", "size"))
            .sort_values("avg", ascending=False))
    p = places.merge(cams[["camera_id", "cam_label", "district_en"]], on="camera_id")
    cats = [c for c in cfg.PLACE_CATS if c in set(p["category"])]

    # heatmap: districts (busiest at top) x place types
    per_cam = st.toggle("Per camera (fairer: districts have 1–7 cameras)", value=True, key="loc_percam")
    u = p.drop_duplicates(["district_en", "osm_id"])
    heat = (u.pivot_table(index="district_en", columns="category", values="osm_id", aggfunc="count", fill_value=0)
            .reindex(index=dist.index, columns=cats, fill_value=0))
    if per_cam:
        heat = heat.div(dist["cameras"], axis=0).round(1)
    heat.index = [f"{d}  ({dist.loc[d, 'avg']:.1f} veh · {int(dist.loc[d, 'cameras'])} cam)" for d in heat.index]
    heat.columns = [data.cat_label(c, plural=True).capitalize() for c in heat.columns]
    fig = px.imshow(heat, aspect="auto", text_auto=True, color_continuous_scale=cfg.SEQ_DARK_HIGH,
                    labels=dict(x="", y="", color="Places / camera" if per_cam else "Places"))
    fig.update_xaxes(side="top")
    show(fig, height=max(420, 28 * len(heat) + 120), key="loc_heat")
    _key_finding(cams)

    # one district in detail
    sel = st.selectbox(
        "District", list(dist.index), key="loc_district",
        format_func=lambda d: f"{d}: {dist.loc[d, 'avg']:.1f} vehicles/image · {int(dist.loc[d, 'cameras'])} camera(s)")
    pd_ = p[p["district_en"] == sel]
    c1, c2 = st.columns([3, 2])
    types = c1.multiselect("Place types", cats, default=[c for c in cats if c not in ("food", "parking")],
                           format_func=lambda c: data.cat_label(c, plural=True).capitalize(), key="loc_types")
    named_only = c2.toggle("Named places only", value=True, key="loc_named")
    show_p = pd_[pd_["category"].isin(types)]
    if named_only:
        show_p = show_p[show_p["named"]]
    show_p = show_p.sort_values("distance_m").drop_duplicates("osm_id")

    c1, c2 = st.columns([3, 2])
    with c1:
        cam_pts = cams[cams["district_en"] == sel]
        if show_p.empty:
            st.info("No places of these types.")
        else:
            fig = px.scatter_map(show_p, lat="lat", lon="lon", color="group", hover_name="name",
                                 hover_data={"type": True, "distance_m": ":.0f", "lat": False, "lon": False,
                                             "group": False},
                                 color_discrete_map=cfg.PLACE_GROUP_COLORS,
                                 category_orders={"group": list(cfg.PLACE_GROUPS)},
                                 zoom=14, map_style=cfg.MAP_STYLE,
                                 center={"lat": cam_pts["latitude"].mean(), "lon": cam_pts["longitude"].mean()},
                                 labels={"distance_m": "m from camera", "type": "Type", "group": ""})
            fig.update_traces(marker=dict(size=10))
            fig.add_scattermap(lat=cam_pts["latitude"], lon=cam_pts["longitude"], mode="markers+text",
                               text=cam_pts["camera_id"], textposition="top right", name="📷 Camera",
                               hovertext=cam_pts["cam_label"], hoverinfo="text",
                               textfont=dict(color=cfg.CAMERA_MARKER, size=13),
                               marker=dict(size=16, color=cfg.CAMERA_MARKER))
            show(fig, height=460, key="loc_places_map")
    with c2:
        tbl = (show_p[["type", "name", "distance_m", "cam_label"]]
               .rename(columns={"type": "Type", "name": "Name", "distance_m": "Distance (m)",
                                "cam_label": "Nearest camera"})
               .sort_values(["Type", "Distance (m)"]))
        tbl["Distance (m)"] = tbl["Distance (m)"].round(0).astype(int)
        st.dataframe(tbl, width="stretch", hide_index=True, height=460)
    st.caption(f"{len(show_p)} places shown. Places can sit just across a district border, since they are "
               "matched by distance to the camera, not by district.")


# ---------------------------------------------------------------------------
# 2. Key finding: busiest vs quietest cameras (links the scraped places to the YOLO counts)
# ---------------------------------------------------------------------------
MAJOR_ROADS = {"road_motorway", "road_trunk", "road_primary"}
MINOR_ROADS = {"road_residential", "road_unclassified", "road_tertiary"}


def _phrase(col: str, q: float, b: float) -> str:
    thing = data.cat_label(col[6:-5], plural=True) if col.startswith("osm_n_") else data.pretty(col).lower()
    if q > 0 and b > 0:
        r = b / q
        how = f"**{r:.1f}× as many**" if r >= 1 else f"**{1 / r:.1f}× fewer**"
    else:
        how = "**more**" if b > q else "**fewer**"
    return f"{how} {thing} ({b:.1f} vs {q:.1f})"


def _key_finding(cams):
    n = max(5, len(cams) // 4)
    ranked = cams.sort_values("avg_vehicles", ascending=False)
    busy, quiet = ranked.head(n), ranked.tail(n)
    # counts only: distance columns are blank when nothing is within 500 m, so their averages mislead
    feats = [c for c in data.feature_cols(cams) if data.feature_kind(c) == "count" and cams[c].nunique() > 1]
    rho = data.spearman(cams[feats], cams["avg_vehicles"]).dropna()
    top = [c for c in rho.abs().sort_values(ascending=False).index if abs(rho[c]) >= WEAK][:3]

    with st.container(border=True):
        if not top:
            st.markdown("**Key finding:** with the current filters, no nearby feature clearly separates "
                        "busy cameras from quiet ones.")
            return
        bullets = "\n".join(f"- {_phrase(c, float(quiet[c].mean()), float(busy[c].mean()))}" for c in top)
        st.markdown(f"**🔑 Key finding:** compared with the **{n} quietest** cameras, the **{n} busiest** have, "
                    f"within 500 m:\n{bullets}")
        major_up = any(c[6:-5] in MAJOR_ROADS and rho[c] > 0 for c in top)
        minor_down = any(c[6:-5] in MINOR_ROADS and rho[c] < 0 for c in top)
        if major_up:
            st.markdown("**In short:** busy cameras sit on major roads"
                        + (", quiet ones on side streets." if minor_down else "."))
        st.caption(f"Busiest = avg ≥ {busy['avg_vehicles'].min():.1f} vehicles/image, quietest = avg ≤ "
                   f"{quiet['avg_vehicles'].max():.1f}. Places/roads from OpenStreetMap. Association, not cause.")
