"""OpenStreetMap (Overpass API): places and roads within OSM_RADIUS_M of every camera.

Outputs:
  external_data/clean/osm_nearby_places_long.csv   one row per place/road near a camera (full detail)
  external_data/clean/osm_camera_features.csv      one row per camera: counts, nearest distances, road names
The 'long' file lets you recompute features for another radius or category without re-downloading.
"""
import time
from collections import defaultdict

import pandas as pd

import common
import config
from common import log

ENDPOINTS = ["https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter"]

# category -> (OSM tag key, accepted values). Edit freely; the query and the classifier both use this.
POI_RULES = {
    "school":            ("amenity", {"school", "kindergarten"}),
    "university":        ("amenity", {"university", "college"}),
    "hospital":          ("amenity", {"hospital", "clinic"}),
    "mall":              ("shop", {"mall", "department_store"}),
    "supermarket":       ("shop", {"supermarket", "convenience"}),
    "market":            ("amenity", {"marketplace"}),
    "food":              ("amenity", {"restaurant", "fast_food", "food_court", "cafe"}),
    "place_of_worship":  ("amenity", {"place_of_worship"}),
    "parking":           ("amenity", {"parking"}),
    "fuel":              ("amenity", {"fuel"}),
    "train_station":     ("railway", {"station", "subway_entrance"}),   # BTS / MRT / ARL
    "bus_stop":          ("highway", {"bus_stop"}),
    "traffic_signals":   ("highway", {"traffic_signals"}),
    "pedestrian_crossing": ("highway", {"crossing"}),
}
ROAD_CLASSES = ["motorway", "trunk", "primary", "secondary", "tertiary", "residential", "unclassified"]


def build_query(lat, lon, r):
    by_key = defaultdict(set)
    for key, vals in POI_RULES.values():
        by_key[key] |= vals
    parts = [f'nwr(around:{r},{lat},{lon})["{k}"~"^({"|".join(sorted(v))})$"];' for k, v in by_key.items()]
    roads = "|".join(ROAD_CLASSES)
    parts.append(f'way(around:{r},{lat},{lon})["highway"~"^({roads})$"];')
    return "[out:json][timeout:60];(\n" + "\n".join(parts) + "\n);out tags center;"


def fetch(session, cam, r):
    cache = config.RAW_DIR / "overpass" / f"cam{cam.camera_id}_r{r}.json"
    data = common.read_json_cache(cache)
    if data is not None:
        return data
    query = build_query(cam.latitude, cam.longitude, r)
    for url in ENDPOINTS:
        try:
            resp = session.post(url, data={"data": query}, timeout=120)
            resp.raise_for_status()
            data = resp.json()
            common.write_json_cache(cache, data)
            time.sleep(2)
            return data
        except Exception as e:
            log.warning("camera %s: %s failed (%s)", cam.camera_id, url, e)
    raise RuntimeError("all Overpass endpoints failed")


def classify(el):
    """Return the list of categories an OSM element belongs to."""
    tags = el.get("tags", {})
    cats = [c for c, (k, vals) in POI_RULES.items() if tags.get(k) in vals]
    if el["type"] == "way" and tags.get("highway") in ROAD_CLASSES:
        cats.append(f"road_{tags['highway']}")
    return cats


def element_rows(cam, data):
    rows = []
    for el in data.get("elements", []):
        lat = el.get("lat") or el.get("center", {}).get("lat")
        lon = el.get("lon") or el.get("center", {}).get("lon")
        if lat is None:
            continue
        tags = el.get("tags", {})
        for cat in classify(el):
            rows.append({"camera_id": cam.camera_id, "osm_type": el["type"], "osm_id": el["id"],
                         "category": cat, "name": tags.get("name:en") or tags.get("name"),
                         "lat": lat, "lon": lon,
                         "distance_m": float(common.haversine_m(cam.latitude, cam.longitude, lat, lon))})
    return rows


def make_features(long_df, camera_ids, r):
    cats = list(POI_RULES) + [f"road_{c}" for c in ROAD_CLASSES]
    out = pd.DataFrame({"camera_id": list(camera_ids)})
    counts = long_df.groupby(["camera_id", "category"]).size().unstack(fill_value=0)
    nearest = long_df[long_df["category"].isin(POI_RULES)].groupby(["camera_id", "category"])["distance_m"].min().unstack()
    for c in cats:
        out[f"osm_n_{c}_{r}m"] = out["camera_id"].map(counts[c]) if c in counts else 0
        out[f"osm_n_{c}_{r}m"] = out[f"osm_n_{c}_{r}m"].fillna(0).astype(int)
    for c in POI_RULES:
        out[f"osm_nearest_{c}_m"] = out["camera_id"].map(nearest[c]) if c in nearest else float("nan")
    roads = long_df[long_df["category"].str.startswith("road_") & long_df["name"].notna()]
    names = roads.groupby("camera_id")["name"].apply(lambda s: "; ".join(sorted(set(s))))
    out["osm_road_names"] = out["camera_id"].map(names)
    return out


def main():
    r = config.OSM_RADIUS_M
    session = common.make_session()
    cams = common.load_cameras()
    rows, failed = [], []
    for cam in cams.itertuples():
        try:
            rows += element_rows(cam, fetch(session, cam, r))
            log.info("camera %s ok", cam.camera_id)
        except Exception as e:
            log.warning("camera %s skipped: %s", cam.camera_id, e)
            failed.append(cam.camera_id)
    long_df = pd.DataFrame(rows, columns=["camera_id", "osm_type", "osm_id", "category", "name",
                                          "lat", "lon", "distance_m"])
    common.save_csv(long_df, "osm_nearby_places_long.csv")
    done = [c for c in cams["camera_id"] if c not in failed]
    common.save_csv(make_features(long_df, done, r), "osm_camera_features.csv")
    if failed:
        log.warning("re-run the script to retry these cameras: %s", failed)


if __name__ == "__main__":
    main()
