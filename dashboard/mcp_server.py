"""
MCP server: the Bangkok CCTV traffic data as tools an LLM can call.

- Used in-process by the dashboard's "Ask the data" tab (views/chat.py).
- Also runs on its own (stdio), e.g. for Claude Desktop or the MCP Inspector:
      python dashboard/mcp_server.py
      fastmcp dev dashboard/mcp_server.py
"""
import sys
from pathlib import Path
from typing import Annotated, Literal

import pandas as pd
from fastmcp import FastMCP
from pydantic import Field

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as cfg  # noqa: E402
import data  # noqa: E402

mcp = FastMCP(
    "Bangkok CCTV Traffic",
    instructions="Traffic counts from 100 Bangkok CCTV cameras (25-31 Aug 2026). Images exist ONLY 06:00-21:00 "
                 "each day (about every 10 min per camera; last snapshot at 21:00); no data 21:01-05:59. "
                 "Vehicles per image = avg vehicles detected by YOLO in one CCTV snapshot.",
)

# ---------------------------------------------------------------------------
# data (the dashboard passes in its cached frame; standalone loads it here)
# ---------------------------------------------------------------------------
_STATE = {"df": None, "source": None, "cams": None, "places": None}


def set_data(df: pd.DataFrame, source: str | None = None):
    if _STATE["df"] is not df:
        _STATE.update(df=df, source=source, cams=None)


def set_places(places: pd.DataFrame | None):
    if places is not None:
        _STATE["places"] = places


def _places() -> pd.DataFrame:
    if _STATE["places"] is None:
        if not cfg.PLACES_CSV.exists():
            raise ValueError("Nearby-places data (osm_nearby_places_long.csv) is not available.")
        _STATE["places"] = data.load_places()
    return _STATE["places"]


def _df() -> pd.DataFrame:
    if _STATE["df"] is None:
        name, path = next((n, p) for n, p in cfg.COUNT_SOURCES.items() if p.exists())
        set_data(data.merge(data.load_images(), data.load_counts(path)), name)
    return _STATE["df"]


def _cams() -> pd.DataFrame:
    """Per-camera table over all images (cached)."""
    if _STATE["cams"] is None:
        d = _df()
        t = data.camera_table(d, data.classes_in(d))
        names = d.drop_duplicates("camera_id").set_index("camera_id")
        t["name_en"] = t["camera_id"].map(names["location_en"])
        t["name_th"] = t["camera_id"].map(names["location"]) if "location" in names else None
        _STATE["cams"] = t.sort_values("avg_vehicles", ascending=False).reset_index(drop=True)
    return _STATE["cams"]


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------
Vehicle = Literal["all", "car", "motorcycle", "bus", "truck"]
CameraId = Annotated[str | None, Field(description="Camera ID, e.g. '112'. Use find_cameras to look one up.")]
District = Annotated[str | None, Field(description="District name in English, e.g. 'Ratchathewi'.")]
Day = Annotated[str | None, Field(description="Day of week, e.g. 'Monday'.")]
Weekend = Annotated[bool | None, Field(description="True = Sat/Sun only, False = Mon-Fri only.")]
Hour = Annotated[int | None, Field(description="Hour of day 6-21 (24h clock).")]
VehicleArg = Annotated[Vehicle, Field(description="Which vehicles to count. 'all' = every vehicle type.")]


def _r(x, n: int = 2):
    return None if x is None or pd.isna(x) else round(float(x), n)


def _col(vehicle: str) -> str:
    return "n_vehicles" if vehicle == "all" else vehicle


def _name(row) -> str:
    en, th = row.get("name_en"), row.get("name_th")
    return str(en if pd.notna(en) else th if pd.notna(th) else "(no name)")


def _filter(d, camera_id=None, district=None, day=None, weekend=None, hour=None) -> pd.DataFrame:
    m = pd.Series(True, index=d.index)
    if camera_id is not None:
        cid = str(camera_id).strip()
        if cid not in set(d["camera_id"]):
            raise ValueError(f"Unknown camera_id '{cid}'. Use find_cameras to look up camera IDs.")
        m &= d["camera_id"].eq(cid)
    if district:
        names = d["district_en"].dropna().unique()
        hit = [x for x in names if x.lower() == district.strip().lower()] or \
              [x for x in names if district.strip().lower() in x.lower()]
        if not hit:
            raise ValueError(f"Unknown district '{district}'. Valid: {', '.join(sorted(names))}")
        m &= d["district_en"].isin(hit)
    if day:
        full = [x for x in cfg.DOW_ORDER if x.lower().startswith(day.strip().lower()[:3])]
        if not full:
            raise ValueError(f"Unknown day '{day}'. Use Monday ... Sunday.")
        m &= d["day_name"].eq(full[0])
    if weekend is not None:
        m &= d["weekend"].eq("Weekend" if weekend else "Weekday")
    if hour is not None:
        m &= d["hour"].eq(int(hour))
    out = d[m]
    if out.empty:
        raise ValueError("No images match these filters (data covers 25-31 Aug 2026, hours 6-21).")
    return out


# ---------------------------------------------------------------------------
# tools
# ---------------------------------------------------------------------------
def dataset_overview() -> dict:
    """What the dataset covers plus city-wide headline numbers. Call this first for general questions."""
    d = _df()
    clock = d["timestamp"].dt.floor("10min").dt.strftime("%H:%M")
    first, last = clock.min(), clock.max()
    hourly = d.groupby("hour")["n_vehicles"].mean()
    return {
        "counts_source": _STATE["source"],
        "images": int(len(d)),
        "cameras": int(d["camera_id"].nunique()),
        "districts": int(d["district_en"].nunique()),
        "dates": f"{d['timestamp'].min():%Y-%m-%d} to {d['timestamp'].max():%Y-%m-%d}",
        "hours": f"{first}-{last}",
        "capture_schedule": f"About one snapshot every 10 minutes per camera, only between {first} and {last} "
                            "each day (the last snapshot is at 21:00). No images overnight, so this is NOT 24/7 data.",
        "hour_21_note": "The 21:00 hour holds only the single 21:00 snapshot per camera, so 21:00 figures are thin.",
        "images_per_camera": int(round(len(d) / d["camera_id"].nunique())),
        "night_means": "Evening after sunset (about 18:30-21:00); counts there are less reliable.",
        "avg_vehicles_per_image": _r(d["n_vehicles"].mean()),
        "avg_per_image_by_type": {c: _r(d[c].mean()) for c in data.classes_in(d)},
        "busiest_hour": f"{int(hourly.idxmax()):02d}:00",
        "quietest_hour": f"{int(hourly.idxmin()):02d}:00",
        "weekday_avg": _r(d.loc[d["weekend"] == "Weekday", "n_vehicles"].mean()),
        "weekend_avg": _r(d.loc[d["weekend"] == "Weekend", "n_vehicles"].mean()),
    }


def find_cameras(
    query: Annotated[str, Field(description="Camera ID, place/road name (English or Thai) or district.")],
    limit: Annotated[int, Field(description="Max results.", ge=1, le=30)] = 10,
) -> list[dict]:
    """Look up cameras by ID, location name (English or Thai) or district. Returns IDs to use in other tools."""
    t, q = _cams(), query.strip().lower()
    hay = (t["camera_id"].astype(str) + " | " + t["name_en"].fillna("").astype(str) + " | "
           + t["name_th"].fillna("").astype(str) + " | " + t["district_en"].fillna("").astype(str)).str.lower()
    hit = t[t["camera_id"].eq(query.strip()) | hay.str.contains(q, regex=False)]
    return [{"camera_id": r["camera_id"], "name": _name(r), "district": r["district_en"],
             "avg_vehicles_per_image": _r(r["avg_vehicles"], 1)} for _, r in hit.head(limit).iterrows()]


def camera_stats(camera_id: Annotated[str, Field(description="Camera ID, e.g. '112'.")]) -> dict:
    """Full profile of one camera: rank, vehicle mix, peak hours, weekday vs weekend, rain vs dry, nearby places."""
    d = _df()
    one = _filter(d, camera_id=camera_id)
    t = _cams()
    row = t[t["camera_id"] == one["camera_id"].iloc[0]].iloc[0]
    prof = one.groupby("hour")["n_vehicles"].mean()
    nearby = {data.pretty(c).replace("No. of ", "").replace(" within 500 m", ""): int(row[c])
              for c in t.columns if c.startswith("osm_n_") and pd.notna(row[c]) and row[c] > 0}
    return {
        "camera_id": row["camera_id"], "name": _name(row), "name_th": row.get("name_th"),
        "district": row["district_en"], "lat": _r(row["latitude"], 5), "lon": _r(row["longitude"], 5),
        "images": int(len(one)),
        "avg_vehicles_per_image": _r(one["n_vehicles"].mean()),
        "city_avg_vehicles_per_image": _r(d["n_vehicles"].mean()),
        "rank_busiest": f"{int(t.index[t['camera_id'] == row['camera_id']][0]) + 1} of {len(t)}",
        "avg_per_image_by_type": {c: _r(one[c].mean()) for c in data.classes_in(d)},
        "peak_hour": f"{int(prof.idxmax()):02d}:00", "quietest_hour": f"{int(prof.idxmin()):02d}:00",
        "weekday_avg": _r(one.loc[one["weekend"] == "Weekday", "n_vehicles"].mean()),
        "weekend_avg": _r(one.loc[one["weekend"] == "Weekend", "n_vehicles"].mean()),
        "raining_avg": _r(one.loc[one["raining"] == "Raining", "n_vehicles"].mean()),
        "dry_avg": _r(one.loc[one["raining"] == "Dry", "n_vehicles"].mean()),
        "places_within_500m": nearby,
    }


def rank_cameras(
    order: Annotated[Literal["busiest", "quietest"], Field(description="Sort direction.")] = "busiest",
    top_n: Annotated[int, Field(ge=1, le=30)] = 10,
    vehicle: VehicleArg = "all",
    hour: Hour = None, day: Day = None, weekend: Weekend = None, district: District = None,
) -> list[dict]:
    """Rank cameras by average vehicles per image, optionally for a given hour / day / weekend / district / vehicle type."""
    f = _filter(_df(), district=district, day=day, weekend=weekend, hour=hour)
    col = _col(vehicle)
    g = f.groupby("camera_id")[col].agg(["mean", "size"])
    g = g[g["size"] >= 5].sort_values("mean", ascending=(order == "quietest")).head(top_n)
    t = _cams().set_index("camera_id")
    return [{"rank": i + 1, "camera_id": cid, "name": _name(t.loc[cid]), "district": t.loc[cid, "district_en"],
             f"avg_{'vehicles' if vehicle == 'all' else vehicle}_per_image": _r(r["mean"]), "images": int(r["size"])}
            for i, (cid, r) in enumerate(g.iterrows())]


def hourly_profile(
    camera_id: CameraId = None, district: District = None, day: Day = None, weekend: Weekend = None,
    vehicle: VehicleArg = "all",
) -> dict:
    """Average vehicles per image for each hour of the day (city-wide, or for one camera / district / day)."""
    f = _filter(_df(), camera_id=camera_id, district=district, day=day, weekend=weekend)
    p = f.groupby("hour")[_col(vehicle)].mean()
    return {"by_hour": {f"{int(h):02d}:00": _r(v) for h, v in p.items()},
            "peak_hour": f"{int(p.idxmax()):02d}:00", "quietest_hour": f"{int(p.idxmin()):02d}:00",
            "images": int(len(f)),
            "note": "Images exist only 06:00-21:00 (21:00 = one snapshot per camera); no overnight images."}


def day_of_week_profile(camera_id: CameraId = None, district: District = None, vehicle: VehicleArg = "all") -> dict:
    """Average vehicles per image for each day of the week (city-wide, or for one camera / district)."""
    f = _filter(_df(), camera_id=camera_id, district=district)
    p = f.groupby("day_name")[_col(vehicle)].mean().reindex(cfg.DOW_ORDER).dropna()
    return {"by_day": {k: _r(v) for k, v in p.items()},
            "busiest_day": p.idxmax(), "quietest_day": p.idxmin(),
            "note": "Only one week of data, so each day is a single date (25-31 Aug 2026)."}


def weather_effect(camera_id: CameraId = None, district: District = None, hour: Hour = None,
                   vehicle: VehicleArg = "all") -> dict:
    """How rain relates to traffic: averages by rain intensity, plus raining vs dry compared at the same hour."""
    f = _filter(_df(), camera_id=camera_id, district=district, hour=hour)
    col = _col(vehicle)
    cat = f.groupby("rain_cat")[col].agg(["mean", "size"]).reindex(cfg.RAIN_LABELS).dropna()
    by_h = f.groupby(["hour", "raining"])[col].mean().unstack()
    same_hour = None
    if {"Raining", "Dry"} <= set(by_h.columns):
        both = by_h.dropna()
        if len(both):
            same_hour = _r((both["Raining"] - both["Dry"]).mean())
    return {
        "by_rain_intensity": {k: {"avg_per_image": _r(r["mean"]), "images": int(r["size"])} for k, r in cat.iterrows()},
        "raining_avg": _r(f.loc[f["raining"] == "Raining", col].mean()),
        "dry_avg": _r(f.loc[f["raining"] == "Dry", col].mean()),
        "raining_minus_dry_at_same_hour": same_hour,
        "note": "Hourly Open-Meteo weather. Same-hour comparison removes the time-of-day effect. Association, not cause.",
    }


def compare_districts(
    order: Annotated[Literal["busiest", "quietest"], Field(description="Sort direction.")] = "busiest",
    top_n: Annotated[int, Field(ge=1, le=60)] = 10,
    vehicle: VehicleArg = "all",
) -> list[dict]:
    """Rank districts by average vehicles per image (mean of their cameras' averages)."""
    t = _cams()
    col = "avg_vehicles" if vehicle == "all" else f"avg_{vehicle}"
    g = t.groupby("district_en").agg(avg=(col, "mean"), cameras=("camera_id", "size"))
    g = g.sort_values("avg", ascending=(order == "quietest")).head(top_n)
    return [{"rank": i + 1, "district": k, "avg_per_image": _r(r["avg"]), "cameras": int(r["cameras"])}
            for i, (k, r) in enumerate(g.iterrows())]


def location_factors(top_n: Annotated[int, Field(ge=1, le=30)] = 10) -> list[dict]:
    """Which nearby features (counts of malls, schools, bus stops, road types within 500 m, district density...) go
    with busier cameras. Spearman correlation across cameras; association, not cause."""
    t = _cams()
    feats = [c for c in data.feature_cols(t) if data.feature_kind(c) != "distance" and t[c].nunique() > 1]
    rho = data.spearman(t[feats], t["avg_vehicles"]).dropna()
    rho = rho.reindex(rho.abs().sort_values(ascending=False).index).head(top_n)
    return [{"feature": data.pretty(k), "spearman_rho": _r(v),
             "direction": "busier cameras have more/higher" if v > 0 else "busier cameras have less/lower"}
            for k, v in rho.items()]


PlaceType = Literal[tuple(cfg.PLACE_CATS)]


def nearby_places(
    camera_id: CameraId = None, district: District = None,
    category: Annotated[PlaceType | None, Field(description="Only this type of place.")] = None,
    limit: Annotated[int, Field(ge=1, le=50)] = 20,
) -> dict:
    """List named places (malls, markets, schools, universities, hospitals, temples, train stations, bus stops...)
    within ~500 m of one camera or of a district's cameras, nearest first, plus counts per place type."""
    if camera_id is None and not district:
        raise ValueError("Give a camera_id or a district (use find_cameras to look up a camera).")
    sub = _filter(_df(), camera_id=camera_id, district=district)
    p = _places()
    p = p[p["camera_id"].isin(set(sub["camera_id"]))]
    if category:
        p = p[p["category"] == category]
    p = p.sort_values("distance_m").drop_duplicates("osm_id")
    counts = p.groupby("category").size().sort_values(ascending=False)
    named = p[p["named"]].head(limit)
    return {
        "cameras": sorted(set(sub["camera_id"]), key=lambda x: (len(x), x)),
        "places_by_type": {data.cat_label(k, plural=True): int(v) for k, v in counts.items()},
        "nearest_named_places": [{"type": r["type"], "name": r["name"], "distance_m": int(round(r["distance_m"])),
                                  "camera_id": r["camera_id"]} for _, r in named.iterrows()],
        "note": "OpenStreetMap places within 500 m of the camera(s).",
    }


ASSETS = Path(__file__).resolve().parent / "assets"
MODEL_ABOUT = {
    "YOLO11s": "small, pretrained on everyday photos (COCO), no CCTV training; the first full run",
    "YOLO26s": "small, pretrained on everyday photos (COCO), no CCTV training",
    "YOLO26m": "medium, pretrained on everyday photos (COCO), no CCTV training",
    "YOLO26s fine-tuned": "YOLO26s fine-tuned on 273 hand-corrected CCTV images (Roboflow)",
    "YOLO26m fine-tuned": "YOLO26m fine-tuned on 273 hand-corrected CCTV images (Roboflow); USED FOR ALL DASHBOARD COUNTS",
}


def _asset(name):
    p = ASSETS / name
    return pd.read_csv(p) if p.exists() else None


def model_info() -> dict:
    """How vehicles were detected and how accurate that is: the 5 YOLO models compared (pretrained vs fine-tuned),
    accuracy on hand-labelled test images, counting error, per vehicle type scores, before/after on all images,
    and caveats. Use for any question about the model, accuracy, reliability, fine-tuning or undercounting."""
    out = {
        "models": MODEL_ABOUT,
        "how_labels_were_made": "273 CCTV frames hand-corrected in Roboflow, split 191 train / 55 validation / "
                                "27 test. Classes: car, motorcycle, bus, truck (+ person, bicycle, not used).",
        "settings": "Image size 640, confidence cut-off 0.25. A detection is correct if it overlaps a labelled "
                    "vehicle of the same type by at least 50% (IoU >= 0.5).",
    }
    ev = _asset("model_eval.csv")
    if ev is not None:
        out["test_set"] = (f"{int(ev['images'].iloc[0])} held-out test images with {int(ev['true_vehicles'].iloc[0])} "
                           f"labelled vehicles (about {ev['true_per_image'].iloc[0]:.1f} per image); "
                           "no model trained on them")
        out["accuracy_on_test_images"] = [{
            "model": r["model"], "precision": _r(r["precision"]), "recall": _r(r["recall"]), "mAP50": _r(r["map50"]),
            "count_error_per_image": _r(r["count_mae"], 1), "count_bias_per_image": _r(r["count_bias"], 1),
            "AP50_by_type": {c: _r(r[f"ap50_{c}"]) for c in cfg.VEHICLES if f"ap50_{c}" in r}}
            for _, r in ev.iterrows()]
        out["metric_meanings"] = {
            "precision": "share of the model's boxes that are real vehicles",
            "recall": "share of real vehicles the model finds",
            "mAP50": "overall detection score 0-1 (higher is better)",
            "count_error_per_image": "average |predicted - true| vehicles per image (lower is better)",
            "count_bias_per_image": "average predicted - true; negative means it undercounts"}
    cc = _asset("model_compare_counts.csv")
    if cc is not None:
        v = cc.pivot_table(index="model", columns="type", values="avg_per_image")
        out["avg_detections_per_image_on_1000_daytime_frames"] = {
            m: {c: _r(v.loc[m, c]) for c in cfg.VEHICLES if c in v.columns} for m in v.index}
    summ = _asset("model_summary.csv")
    if summ is not None:
        s = summ[summ["scope"] == "all"].pivot_table(index="metric", columns="model", values="value")
        out["all_60k_images_before_vs_after"] = {
            m.replace("Pretrained (yolo11s)", "YOLO11s").replace("Fine-tuned (yolo26m)", "YOLO26m fine-tuned"): {
                "vehicles_per_image": _r(s.loc["n_vehicles", m]), "motorcycles_per_image": _r(s.loc["motorcycle", m]),
                "share_of_images_with_zero_vehicles": _r(s.loc["zero_vehicle_share", m], 3)} for m in s.columns}
    for m, f in (("YOLO26s fine-tuned", "yolo26s_ft_training.csv"), ("YOLO26m fine-tuned", "yolo26m_ft_training.csv")):
        t = _asset(f)
        if t is not None:
            fit = 0.1 * t["metrics/mAP50(B)"] + 0.9 * t["metrics/mAP50-95(B)"]
            b = t.loc[fit.idxmax()]
            out.setdefault("training", {})[m] = (f"best epoch {int(b['epoch'])} of {int(t['epoch'].max())}, "
                                                 f"validation mAP50 {b['metrics/mAP50(B)']:.2f}")
    out["caveats"] = [
        "Only 27 test images: big differences (pretrained vs fine-tuned) are solid; small ones "
        "(YOLO26s vs YOLO26m fine-tuned) and bus/truck scores are noisy.",
        "Buses and trucks are rare in the labels, so fine-tuned bus/truck scores are weak and unreliable.",
        "Even the best model still misses some vehicles (counts run a little low), and night counts are "
        "undercounted because of low light and glare.",
        "A bigger model helped a little (YOLO11s -> YOLO26m), fine-tuning helped much more "
        "(YOLO26m -> YOLO26m fine-tuned).",
    ]
    return out


TOOLS = [dataset_overview, find_cameras, camera_stats, rank_cameras, hourly_profile,
         day_of_week_profile, weather_effect, compare_districts, location_factors, nearby_places, model_info]
for _fn in TOOLS:
    mcp.tool(_fn)

if __name__ == "__main__":
    mcp.run()
