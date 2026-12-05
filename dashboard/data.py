"""Loading and shaping the data. Plain pandas (no streamlit) so it can be reused anywhere."""
from pathlib import Path

import numpy as np
import pandas as pd

import config as cfg


def load_images(path: Path = cfg.IMAGES_CSV) -> pd.DataFrame:
    """images_clean.csv -> one row per image with tidy helper columns."""
    want = lambda c: c in cfg.IMAGE_COLS or c.startswith(("osm_n_", "osm_nearest_"))
    df = pd.read_csv(path, usecols=want)
    df["timestamp"] = pd.to_datetime(df["timestamp"], errors="coerce")
    df["date"] = df["timestamp"].dt.normalize()
    df["camera_id"] = df["camera_id"].astype(str)

    name = df["location_en"]
    if "location" in df.columns:
        name = name.fillna(df["location"])  # Thai name when there's no English one
    df["cam_label"] = df["camera_id"] + " · " + name.fillna("(no name)").astype(str)

    df["weekend"] = np.where(df["day_name"].isin(["Saturday", "Sunday"]), "Weekend", "Weekday")
    df["light"] = np.where(df["is_daylight"].astype(bool), "Day", "Night")
    df["rain_cat"] = pd.cut(df["om_precip_mm"], cfg.RAIN_BINS, labels=cfg.RAIN_LABELS).astype(str)
    df["raining"] = np.where(df["om_is_raining"].astype(bool), "Raining", "Dry")
    return df


def load_counts(path: Path) -> pd.DataFrame:
    """A yolo_counts*.csv -> path + count columns. Rows where YOLO failed become NaN (not 0)."""
    c = pd.read_csv(path)
    num = [x for x in cfg.COUNT_COLS if x in c.columns]
    if "error" in c.columns:
        bad = c["error"].notna() & c["error"].astype(str).str.strip().ne("")
        if bad.any():
            c[num] = c[num].astype("float64")
            c.loc[bad, num] = np.nan
    c = c[["path", *num]].drop_duplicates("path", keep="last")
    present = [v for v in cfg.VEHICLES if v in c.columns]
    if present:  # total = the vehicle types the dashboard shows (car, motorcycle, bus, truck)
        c["n_vehicles"] = c[present].sum(axis=1, min_count=1)
    return c


def merge(images: pd.DataFrame, counts: pd.DataFrame) -> pd.DataFrame:
    return images.merge(counts, on="path", how="left")


def classes_in(df: pd.DataFrame) -> list[str]:
    return [v for v in cfg.VEHICLES if v in df.columns]


def feature_cols(df: pd.DataFrame) -> list[str]:
    """Location features (constant per camera) that can be compared against traffic."""
    osm = [c for c in df.columns if c.startswith(("osm_n_", "osm_nearest_"))]
    district = [c for c in ("district_density_per_km2", "district_population") if c in df.columns]
    return district + osm


def night_spans(df: pd.DataFrame) -> list[tuple[int, int]]:
    """Runs of consecutive hours where most images are at night, e.g. [(19, 21)]."""
    share = df.groupby("hour")["light"].apply(lambda s: s.eq("Night").mean())
    spans = []
    for h in sorted(int(h) for h in share[share > 0.5].index):
        if spans and h == spans[-1][1] + 1:
            spans[-1] = (spans[-1][0], h)
        else:
            spans.append((h, h))
    return spans


def spearman(features: pd.DataFrame, target: pd.Series) -> pd.Series:
    """Spearman correlation of each column with target (Pearson on ranks), without needing scipy."""
    return features.rank().corrwith(target.rank())


def camera_table(f: pd.DataFrame, classes: list[str]) -> pd.DataFrame:
    """One row per camera: location info + average counts over the filtered images."""
    static = [c for c in ("cam_label", "latitude", "longitude", "district_en") if c in f.columns]
    static += feature_cols(f)
    g = f.groupby("camera_id")
    t = g[static].first()
    t["images"] = g.size()
    t["avg_vehicles"] = g["n_vehicles"].mean()
    for c in classes:
        t[f"avg_{c}"] = g[c].mean()
    if "motorcycle" in classes:
        share = g["motorcycle"].sum() / g["n_vehicles"].sum()
        t["motorcycle_share"] = share.replace([np.inf, -np.inf], np.nan)
    return t.reset_index()


def load_places(path: Path = cfg.PLACES_CSV) -> pd.DataFrame:
    """OSM places within ~500 m of each camera (one row per camera x place), places only (no roads)."""
    p = pd.read_csv(path)
    p["camera_id"] = p["camera_id"].astype(str)
    p = p[p["category"].isin(cfg.PLACE_CATS)].drop_duplicates(["camera_id", "osm_id"])
    p["type"] = p["category"].map(lambda c: cat_label(c).capitalize())
    group_of = {c: g for g, cats in cfg.PLACE_GROUPS.items() for c in cats}
    p["group"] = p["category"].map(group_of).fillna("Other")
    p["named"] = p["name"].notna()
    p["name"] = p["name"].fillna("(unnamed)")
    return p.reset_index(drop=True)


def cat_label(cat: str, plural: bool = False) -> str:
    one, many = cfg.CAT_LABELS.get(cat, (cat.replace("_", " "),) * 2)
    return many if plural else one


def feature_kind(col: str) -> str:
    return "count" if col.startswith("osm_n_") else "distance" if col.startswith("osm_nearest_") else "district"


def pretty(col: str) -> str:
    """Readable names for feature / count columns."""
    if col.startswith("osm_n_") and col.endswith("_500m"):
        return f"No. of {cat_label(col[6:-5], plural=True)} within 500 m"
    if col.startswith("osm_nearest_") and col.endswith("_m"):
        return f"Distance to nearest {cat_label(col[12:-2])} (m)"
    return {
        "district_density_per_km2": "District density (people/km²)",
        "district_population": "District population",
        "n_vehicles": "All vehicles",
        "avg_vehicles": "Avg vehicles / image",
        "motorcycle_share": "Motorcycle share",
        "images": "Images",
    }.get(col, col.replace("_", " ").capitalize())
