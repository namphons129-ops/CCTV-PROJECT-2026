"""Assign each camera to a Bangkok district using Nominatim (OpenStreetMap) reverse geocoding.

Needs 02_districts_wikipedia.py first (to match names to the Wikipedia spelling).
Output: external_data/clean/camera_district.csv   key: camera_id
Nominatim policy: max 1 request/second, identifying User-Agent (set in config.py).
"""
import time

import pandas as pd

import common
import config
from common import log

API = "https://nominatim.openstreetmap.org/reverse"
# OSM address fields that may hold the district (khet), most likely first
FIELDS = ["city_district", "district", "county", "suburb", "quarter", "neighbourhood", "city", "state_district"]


def reverse(session, cam):
    cache = config.RAW_DIR / "nominatim" / f"cam{cam.camera_id}.json"
    data = common.read_json_cache(cache)
    if data is not None:
        return data
    params = {"lat": cam.latitude, "lon": cam.longitude, "format": "jsonv2", "zoom": 16,
              "addressdetails": 1, "accept-language": "en"}
    r = session.get(API, params=params, timeout=60)
    r.raise_for_status()
    data = r.json()
    common.write_json_cache(cache, data)
    time.sleep(1.1)
    return data


def match_district(address, valid_keys):
    """Try every address field until one matches a known district name."""
    for field in FIELDS:
        value = address.get(field)
        if value and common.district_key(value) in valid_keys:
            return field, common.district_key(value)
    return None, None


def main():
    wiki_path = config.CLEAN_DIR / "districts_wikipedia.csv"
    wiki = pd.read_csv(wiki_path, encoding="utf-8-sig") if wiki_path.exists() else None
    if wiki is None:
        log.warning("districts_wikipedia.csv not found - saving raw OSM names only (run 02 first).")
    valid = set(wiki["district_key"]) if wiki is not None else set()
    names = dict(zip(wiki["district_key"], wiki["district_en"])) if wiki is not None else {}

    session = common.make_session()
    rows = []
    for cam in common.load_cameras().itertuples():
        try:
            res = reverse(session, cam)
        except Exception as e:
            log.warning("camera %s failed: %s", cam.camera_id, e)
            continue
        addr = res.get("address", {})
        field, key = match_district(addr, valid)
        rows.append({"camera_id": cam.camera_id, "district_key": key, "district_en": names.get(key),
                     "osm_field_matched": field,
                     "osm_city_district": addr.get("city_district") or addr.get("district"),
                     "osm_suburb": addr.get("suburb") or addr.get("quarter"),
                     "osm_display_name": res.get("display_name")})
    out = pd.DataFrame(rows)
    out["district_method"] = out["district_key"].map(lambda k: "osm_name_match" if isinstance(k, str) else None)
    missing = out["district_key"].isna() if wiki is not None else pd.Series(False, index=out.index)
    if missing.any() and "centroid_lat" in wiki:
        # Fallback: nearest district centroid (approximate near borders - filter on district_method if needed)
        cams = common.load_cameras().set_index("camera_id")
        for i in out.index[missing]:
            c = cams.loc[out.at[i, "camera_id"]]
            d = common.haversine_m(c["latitude"], c["longitude"], wiki["centroid_lat"], wiki["centroid_lon"])
            j = int(d.argmin())
            out.at[i, "district_key"], out.at[i, "district_en"] = wiki.at[j, "district_key"], wiki.at[j, "district_en"]
            out.at[i, "district_method"] = "nearest_centroid"
        log.warning("%d cameras had no OSM name match -> used nearest district centroid:\n%s", missing.sum(),
                    out.loc[missing, ["camera_id", "osm_city_district", "osm_suburb", "district_en"]].to_string(index=False))
    common.save_csv(out, "camera_district.csv")


if __name__ == "__main__":
    main()