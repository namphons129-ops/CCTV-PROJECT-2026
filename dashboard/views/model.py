"""'Model' tab: how vehicles were counted - 5 YOLO models compared.
Reads small files in dashboard/assets/:
    model_summary.csv, model_sample_images.csv      build_model_assets.py (full 60k runs: YOLO11s vs YOLO26m fine-tuned)
    model_sample_boxes.csv, model_compare_counts.csv, model_eval.csv   6_compare_models.py (all 5 models)
    yolo26s_ft_training.csv, yolo26m_ft_training.csv                   Colab training logs (results.csv)
Every section shows what it can from whichever files exist."""
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st
from PIL import Image, ImageDraw

import config as cfg
from views._common import show

ASSETS = Path(__file__).resolve().parent.parent / "assets"
PRE, FT = "Pretrained (yolo11s)", "Fine-tuned (yolo26m)"  # names used in model_summary.csv
ORDER = ["YOLO11s", "YOLO26s", "YOLO26m", "YOLO26s fine-tuned", "YOLO26m fine-tuned"]
ABOUT = pd.DataFrame([
    ("YOLO11s", "Small", "Everyday photos (COCO), no CCTV training", "First full run"),
    ("YOLO26s", "Small", "Everyday photos (COCO), no CCTV training", ""),
    ("YOLO26m", "Medium", "Everyday photos (COCO), no CCTV training", ""),
    ("YOLO26s fine-tuned", "Small", "YOLO26s + 273 hand-corrected CCTV images", ""),
    ("YOLO26m fine-tuned", "Medium", "YOLO26m + 273 hand-corrected CCTV images", "Used for all dashboard counts"),
], columns=["Model", "Size", "Trained on", "Role"])
TRAINING = {"YOLO26s fine-tuned": "yolo26s_ft_training.csv", "YOLO26m fine-tuned": "yolo26m_ft_training.csv"}
SCALE = 2  # CCTV frames are small (352x288); draw boxes on a 2x copy so they're visible


@st.cache_data
def _read(name: str, mtime: float) -> pd.DataFrame:
    return pd.read_csv(ASSETS / name, dtype={"camera_id": str})


def _load(name: str):
    p = ASSETS / name
    return _read(name, p.stat().st_mtime) if p.exists() else None


def _color(model: str) -> str:
    """Fine-tuned models in the main colour, pretrained in grey, so the fine-tuning effect stands out."""
    return cfg.COLORS["main"] if "fine-tuned" in model.lower() else cfg.COLORS["reference"]


def _order(models) -> list[str]:
    return [m for m in ORDER if m in set(models)] + [m for m in models if m not in ORDER]


def _best(train: pd.DataFrame) -> pd.Series:
    """Epoch Ultralytics keeps as best.pt: highest 0.1*mAP50 + 0.9*mAP50-95."""
    fit = 0.1 * train["metrics/mAP50(B)"] + 0.9 * train["metrics/mAP50-95(B)"]
    return train.loc[fit.idxmax()]


def _draw(path: Path, boxes: pd.DataFrame) -> Image.Image:
    im = Image.open(path).convert("RGB")
    im = im.resize((im.width * SCALE, im.height * SCALE), Image.LANCZOS)
    d = ImageDraw.Draw(im)
    for r in boxes.itertuples():
        d.rectangle([r.x1 * SCALE, r.y1 * SCALE, r.x2 * SCALE, r.y2 * SCALE],
                    outline=cfg.VEHICLE_COLORS.get(r.name, "#ffffff"), width=3)
    return im


def _count_text(boxes: pd.DataFrame) -> str:
    c = boxes["name"].value_counts()
    parts = [f"{int(c[v])} {v}" for v in cfg.VEHICLES if v in c]
    return f"**{len(boxes)} vehicles**" + (f" ({', '.join(parts)})" if parts else "")


# ---------------------------------------------------------------------------
def render(f, ctx):
    st.subheader("How the vehicles were counted")
    st.caption("Vehicles were counted with YOLO object-detection models. Off-the-shelf models are trained on everyday "
               "photos and miss many motorcycles and small, far-away vehicles in CCTV views, so we hand-corrected "
               "**273 CCTV images** in Roboflow and fine-tuned on them. Five models are compared below; the dashboard "
               "uses **YOLO26m fine-tuned**.")
    st.dataframe(ABOUT, hide_index=True, width="stretch")

    _headline()
    _accuracy()
    _counts()
    _side_by_side(ctx)
    _training()


def _headline():
    summ = _load("model_summary.csv")
    if summ is None:
        return
    st.markdown("#### Before vs after, on all 60,019 images")
    scope = st.radio("Images", ["All images", "Daytime only"], horizontal=True, key="model_scope",
                     help="Both models are weaker at night, so daytime gives the cleaner comparison.")
    s = summ[summ["scope"] == ("all" if scope == "All images" else "daytime")]
    v = s.pivot_table(index="metric", columns="model", values="value")

    def val(metric, model):
        return float(v.loc[metric, model])

    st.caption("First full run (YOLO11s) vs the final model (YOLO26m fine-tuned).")
    k = st.columns(3)
    k[0].metric("Vehicles / image", f"{val('n_vehicles', FT):.1f}",
                f"{val('n_vehicles', FT) - val('n_vehicles', PRE):+.1f} vs YOLO11s")
    k[1].metric("Motorcycles / image", f"{val('motorcycle', FT):.1f}",
                f"{val('motorcycle', FT) - val('motorcycle', PRE):+.1f} vs YOLO11s")
    k[2].metric("Images with no vehicles", f"{val('zero_vehicle_share', FT):.1%}",
                f"{(val('zero_vehicle_share', FT) - val('zero_vehicle_share', PRE)) * 100:+.1f} pts vs YOLO11s",
                delta_color="inverse")


def _accuracy():
    ev = _load("model_eval.csv")
    st.markdown("#### Accuracy against the hand-corrected labels")
    if ev is None:
        st.info("Accuracy for all five models appears here after running `python 6_compare_models.py` "
                "with the Roboflow labels in `roboflow_vehicles/`. Scores from training (fine-tuned models only) "
                "are at the bottom of this tab.")
        return
    ev = ev.set_index("model").loc[_order(ev["model"])].reset_index()
    n_img, n_veh = int(ev["images"].iloc[0]), int(ev["true_vehicles"].iloc[0])
    st.caption(f"All models scored on the same **{n_img} held-out images** ({n_veh} hand-labelled vehicles) that the "
               "fine-tuned models never trained on. Fine-tuned models in colour, pretrained in grey.")
    charts = [("map50", "Detection score (mAP50)", "0–1, higher is better. Overall quality of the boxes.", ".2f"),
              ("recall", "Recall", "Share of real vehicles found. Higher is better.", ".0%"),
              ("count_mae", "Counting error", "Average miss in vehicles per image (|predicted − true|). "
                                              "Lower is better.", ".1f")]
    cols = st.columns(3)
    for col, (metric, title, sub, fmt) in zip(cols, charts):
        fig = px.bar(ev, x=metric, y="model", orientation="h", text=ev[metric].map(lambda x: format(x, fmt)),
                     color="model", color_discrete_map={m: _color(m) for m in ev["model"]},
                     title=title, labels={metric: "", "model": ""})
        fig.update_layout(showlegend=False)
        fig.update_yaxes(autorange="reversed")
        fig.update_traces(textposition="outside", cliponaxis=False)
        with col:
            show(fig, height=300, key=f"model_eval_{metric}")
            st.caption(sub)
    best = ev.loc[ev["map50"].idxmax()]
    true_avg = float(ev["true_per_image"].iloc[0])
    st.markdown(f"Best detector: **{best['model']}** (mAP50 {best['map50']:.2f}). The labelled images hold "
                f"**{true_avg:.1f} vehicles on average**; it is off by **{best['count_mae']:.1f}** per image "
                f"(bias {best['count_bias']:+.1f}, so it tends to "
                f"{'under' if best['count_bias'] < 0 else 'over'}count).")
    with st.expander("Full table"):
        tbl = ev[["model", "precision", "recall", "map50", "ap50_car", "ap50_motorcycle", "ap50_bus", "ap50_truck",
                  "count_mae", "count_bias"]].rename(columns={
                      "model": "Model", "precision": "Precision", "recall": "Recall", "map50": "mAP50",
                      "ap50_car": "AP50 car", "ap50_motorcycle": "AP50 motorcycle", "ap50_bus": "AP50 bus",
                      "ap50_truck": "AP50 truck", "count_mae": "Count error", "count_bias": "Count bias"})
        st.dataframe(tbl.round(2), hide_index=True, width="stretch")
        st.caption("Precision and recall use the dashboard's 0.25 confidence cut-off; a box counts as correct if it "
                   "overlaps a labelled vehicle of the same type by at least 50%.")


def _counts():
    cc = _load("model_compare_counts.csv")
    st.markdown("#### What each model finds on real CCTV frames")
    if cc is None:
        summ = _load("model_summary.csv")
        if summ is None:
            return
        s = summ[(summ["scope"] == "all") & summ["metric"].isin(cfg.VEHICLES)].rename(columns={"metric": "type"})
        s = s.assign(model=s["model"].map({PRE: "YOLO11s", FT: "YOLO26m fine-tuned"}))
        cc = s.rename(columns={"value": "avg_per_image"})
        note = "All 60,019 images. The other three models appear after running `6_compare_models.py`."
    else:
        note = "The same 1,000 daytime images (10 per camera) for every model."
    per = cc[cc["type"].isin(cfg.VEHICLES)]
    totals = per.groupby("model")["avg_per_image"].sum()
    fig = px.bar(per, x="model", y="avg_per_image", color="type",
                 category_orders={"model": _order(per["model"].unique()), "type": cfg.VEHICLES},
                 color_discrete_map=cfg.VEHICLE_COLORS, labels={"avg_per_image": "Avg vehicles per image",
                                                                "model": "", "type": ""})
    for m, t in totals.items():
        fig.add_annotation(x=m, y=t, text=f"{t:.1f}", showarrow=False, yshift=10)
    show(fig, height=380, key="model_counts")
    st.caption(note + " More is not automatically better (a model can also invent vehicles), which is why the "
               "accuracy scores above matter.")


def _side_by_side(ctx):
    imgs, boxes = _load("model_sample_images.csv"), _load("model_sample_boxes.csv")
    if imgs is None or boxes is None:
        return
    st.markdown("#### Same image, two models")
    models = _order(boxes["model"].unique())
    labels = ctx.df.drop_duplicates("camera_id").set_index("camera_id")["cam_label"]
    imgs = imgs.assign(label=imgs["camera_id"].astype(str).map(labels).fillna(imgs["camera_id"].astype(str)))

    c1, c2, c3, c4 = st.columns([2, 2, 3, 1], vertical_alignment="bottom")
    left = c1.selectbox("Left", models, index=0, key="model_left")
    right = c2.selectbox("Right", models, index=len(models) - 1, key="model_right")
    if c4.button("🔀", key="model_shuffle", help="Another camera", width="stretch"):
        st.session_state["model_pick"] = imgs["label"].sample(1).iloc[0]
    pick = c3.selectbox("Camera (one random daytime frame each)", imgs["label"].tolist(), key="model_pick")

    row = imgs[imgs["label"] == pick].iloc[0]
    path = cfg.ROOT / row["path"]
    if not path.exists():
        st.caption(f"Image file not found: {row['path']}")
        return
    b = boxes[boxes["path"] == row["path"]]
    a1, a2 = st.columns(2)
    for col, model in ((a1, left), (a2, right)):
        mb = b[b["model"] == model]
        with col:
            st.image(_draw(path, mb), width="stretch")
            st.markdown(f"**{model}**: {_count_text(mb)}")
    legend = " &nbsp; ".join(f"<span style='color:{cfg.VEHICLE_COLORS[c]}'>■</span> {c}" for c in cfg.VEHICLES)
    st.markdown(f"<span style='font-size:0.9em'>Box colours: {legend}</span>", unsafe_allow_html=True)


def _training():
    logs = {m: _load(f) for m, f in TRAINING.items()}
    logs = {m: t for m, t in logs.items() if t is not None}
    if not logs:
        return
    st.markdown("#### Fine-tuning runs (from training)")
    cols = st.columns(len(logs))
    for col, (m, t) in zip(cols, logs.items()):
        b = _best(t)
        with col:
            st.metric(f"{m}: validation mAP50", f"{b['metrics/mAP50(B)']:.2f}",
                      help=f"Kept epoch {int(b['epoch'])} of {int(t['epoch'].max())}.")
    curve = pd.concat([t[["epoch", "metrics/mAP50(B)"]].assign(model=m) for m, t in logs.items()])
    fig = px.line(curve, x="epoch", y="metrics/mAP50(B)", color="model", markers=True,
                  title="Validation mAP50 during training",
                  color_discrete_map={"YOLO26s fine-tuned": cfg.COLORS["second"],
                                      "YOLO26m fine-tuned": cfg.COLORS["main"]},
                  labels={"metrics/mAP50(B)": "mAP50 (0–1)", "epoch": "Training epoch", "model": ""})
    show(fig, height=320, key="model_training")
    st.caption("Measured during training on the validation images. Training stopped early once scores stopped "
               "improving, and the best epoch was kept. The validation set is small, so scores jump between epochs. "
               "Precision/recall are left out here because training reports them at a different confidence cut-off "
               "than the dashboard; the accuracy section above uses the dashboard's setting.")
