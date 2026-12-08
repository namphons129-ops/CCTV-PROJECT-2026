"""
Bangkok CCTV Traffic Dashboard

Run from the project folder (CCTV PROJECT 2026):
    conda activate dsde
    streamlit run dashboard/app.py

Structure
    config.py   paths, count sources (ROI add-on goes here), constants
    data.py     loading / merging / per-camera table (plain pandas)
    views/      one file per tab, each with render(f, ctx)
"""
from pathlib import Path
from types import SimpleNamespace

import streamlit as st

import config as cfg
import data
from views import camera, chat, locations, map_view, model, overview, time_patterns, weather

st.set_page_config(page_title="Bangkok CCTV Traffic", page_icon="🚦", layout="wide")
# spread the main tabs evenly across the full width
st.markdown("""<style>
[data-testid="stTabs"] [role="tablist"] { width: 100%; gap: 0; }
[data-testid="stTabs"] [data-testid="stTab"] { flex: 1 1 0; justify-content: center; text-align: center; }
</style>""", unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# cached loaders (file mtime is part of the key, so re-running YOLO/ROI reloads)
# ---------------------------------------------------------------------------
@st.cache_data(show_spinner="Loading images_clean.csv …")
def get_images(mtime: float):
    return data.load_images()


@st.cache_data(show_spinner="Loading vehicle counts …")
def get_counts(path: str, mtime: float):
    return data.load_counts(Path(path))


@st.cache_resource(show_spinner="Joining counts to images …", max_entries=3)
def get_merged(path: str, mtime: float, img_mtime: float):
    # cache_resource = shared object, not a copy: never modify it in place
    return data.merge(get_images(img_mtime), get_counts(path, mtime))


@st.cache_data(show_spinner="Loading nearby places …")
def get_places(mtime: float):
    return data.load_places()


def counts_for(p: Path):
    return get_counts(str(p), p.stat().st_mtime)


# ---------------------------------------------------------------------------
# data + sidebar
# ---------------------------------------------------------------------------
if not cfg.IMAGES_CSV.exists():
    st.error(f"Can't find {cfg.IMAGES_CSV}. Run from the project folder: `streamlit run dashboard/app.py`")
    st.stop()
sources = {name: p for name, p in cfg.COUNT_SOURCES.items() if p.exists()}
if not sources:
    st.error("No YOLO count files found. Check COUNT_SOURCES in dashboard/config.py.")
    st.stop()

if len(sources) > 1:  # e.g. once yolo_counts_roi.csv exists
    st.sidebar.header("Counts")
    source = st.sidebar.selectbox("Counts source", list(sources))
else:
    source = next(iter(sources))
src = sources[source]
df = get_merged(str(src), src.stat().st_mtime, cfg.IMAGES_CSV.stat().st_mtime)
classes = data.classes_in(df)

st.sidebar.header("Filters")
days_present = [d for d in cfg.DOW_ORDER if d in set(df["day_name"])]
days = st.sidebar.multiselect("Day of week", days_present, placeholder="All days")
hmin, hmax = int(df["hour"].min()), int(df["hour"].max())
h0, h1 = st.sidebar.slider("Hour of day", hmin, hmax, (hmin, hmax))
light = st.sidebar.radio("Daylight", ["All", "Day", "Night"], horizontal=True, help=cfg.NIGHT_HELP)
districts = st.sidebar.multiselect("District", sorted(df["district_en"].dropna().unique()),
                                   placeholder="All districts")

mask = df["hour"].between(h0, h1)
if days:
    mask &= df["day_name"].isin(days)
if light != "All":
    mask &= df["light"].eq(light)
if districts:
    mask &= df["district_en"].isin(districts)
f = df[mask]
st.sidebar.caption(f"{len(f):,} of {len(df):,} images · {f['camera_id'].nunique()} cameras")

# ---------------------------------------------------------------------------
# page
# ---------------------------------------------------------------------------
d0, d1 = df["timestamp"].min(), df["timestamp"].max()
clock = df["timestamp"].dt.floor("10min").dt.strftime("%H:%M")  # daily capture window, e.g. 06:00–21:00
st.title("🚦 Bangkok CCTV Traffic Dashboard")
st.caption(f"{df['camera_id'].nunique()} cameras · {len(df):,} images · "
           f"{d0:%d %b} – {d1:%d %b %Y}, {clock.min()}–{clock.max()} · counts: **{source}**")

if f.empty:
    st.warning("No images match the filters.")
    st.stop()

n_night = int(f["light"].eq("Night").sum())
if n_night:  # night counts are undercounted (low visibility), so flag it in the sidebar
    st.sidebar.warning(cfg.NIGHT_WARNING.format(share=n_night / len(f)), icon="🌙")

places = get_places(cfg.PLACES_CSV.stat().st_mtime) if cfg.PLACES_CSV.exists() else None
ctx = SimpleNamespace(df=df, classes=classes, source=source, sources=sources, counts_for=counts_for, places=places,
                      light=light, night_spans=data.night_spans(df))

TABS = {
    "Overview": overview,
    "Map": map_view,
    "Time patterns": time_patterns,
    "Weather": weather,
    "Locations": locations,
    "Camera explorer": camera,
    "Model": model,
}
for tab, view in zip(st.tabs(list(TABS)), TABS.values()):
    with tab:
        view.render(f, ctx)

chat.floating_button(ctx)  # 💬 pinned bottom-right on every tab, opens the chat pop-up
