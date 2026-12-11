"""Join all external data onto your per-image metadata.

1) python merge_external.py
      builds external_data/clean/camera_static_features.csv  (one row per camera:
      district + Wikipedia stats + OSM nearby places + nearest Wunderground station)

2) In your notebook:
      import sys; sys.path.append("scraping")
      from merge_external import add_external_features
      df = add_external_features(images_df, camera_col="camera_id", datetime_col="datetime")

`images_df` needs a camera id column and a local (Asia/Bangkok) timestamp column.
Weather/sun/calendar are matched on the hour / date of each image; everything else on camera.
Missing source files are skipped with a warning, so you can merge what you have so far.
"""
import pandas as pd

import common
import config
from common import log


def _read(name, **kw):
    path = config.CLEAN_DIR / name
    if not path.exists():
        log.warning("missing %s - skipping that source", name)
        return None
    return pd.read_csv(path, encoding="utf-8-sig", **kw)


def build_camera_static():
    out = common.load_cameras()
    dist, wiki = _read("camera_district.csv"), _read("districts_wikipedia.csv")
    osm = _read("osm_camera_features.csv")
    if dist is not None:
        out = out.merge(dist[["camera_id", "district_key", "district_en", "district_method"]], on="camera_id", how="left")
        if wiki is not None:
            w = wiki[["district_key", "population", "area_km2", "density_per_km2", "n_subdistricts"]].rename(columns={
                "population": "district_population", "area_km2": "district_area_km2",
                "density_per_km2": "district_density_per_km2", "n_subdistricts": "district_n_subdistricts"})
            out = out.merge(w, on="district_key", how="left")
    if osm is not None:
        out = out.merge(osm, on="camera_id", how="left")
    # nearest Wunderground station for each camera
    dists = pd.DataFrame({s: common.haversine_m(out["latitude"], out["longitude"], lat, lon)
                          for s, (lat, lon) in config.WU_STATIONS.items()})
    out["wu_station"] = dists.idxmin(axis=1)
    out["wu_station_km"] = (dists.min(axis=1) / 1000).round(1)
    common.save_csv(out, "camera_static_features.csv")
    return out


def _weather_hourly():
    w = _read("weather_openmeteo_hourly.csv", parse_dates=["hour"])
    if w is None:
        return None
    w = w.sort_values(["camera_id", "hour"])
    # Open-Meteo hourly precipitation = total of the preceding hour.
    # "Wet road" is a heuristic: it rained within the last WET_ROAD_WINDOW_H hours.
    w["om_precip_recent_mm"] = w.groupby("camera_id")["om_precip_mm"].transform(
        lambda s: s.rolling(config.WET_ROAD_WINDOW_H, min_periods=1).sum())
    w["om_is_raining"] = w["om_precip_mm"] > config.RAIN_MM
    w["om_wet_road_likely"] = w["om_precip_recent_mm"] > config.RAIN_MM
    return w.drop(columns=["om_grid_lat", "om_grid_lon"])


def _wunderground_hourly():
    wu = _read("weather_wunderground_obs.csv", parse_dates=["datetime"])
    if wu is None:
        return None
    wu["hour"] = wu["datetime"].dt.floor("h")
    num = wu.select_dtypes("number").columns.drop("wu_precip_mm", errors="ignore")
    agg = {c: "mean" for c in num}
    agg.update({"wu_precip_mm": "max", "wu_condition": "last"})
    agg = {k: v for k, v in agg.items() if k in wu}
    return wu.groupby(["station", "hour"], as_index=False).agg(agg).rename(columns={"station": "wu_station"})


def add_external_features(df, camera_col="camera_id", datetime_col="datetime"):
    out = df.copy()
    dt = pd.to_datetime(out[datetime_col])
    out["_hour"], out["_date"] = dt.dt.floor("h"), dt.dt.normalize()

    static = _read("camera_static_features.csv")
    if static is None:
        static = build_camera_static()
    keep = [c for c in static.columns if c == "camera_id" or c not in out.columns]
    out = out.merge(static[keep].rename(columns={"camera_id": camera_col}), on=camera_col, how="left")

    w = _weather_hourly()
    if w is not None:
        out = out.merge(w.rename(columns={"camera_id": camera_col, "hour": "_hour"}),
                        on=[camera_col, "_hour"], how="left")

    sun = _read("sun_openmeteo_daily.csv", parse_dates=["date", "sunrise", "sunset"])
    if sun is not None:
        out = out.merge(sun.rename(columns={"camera_id": camera_col, "date": "_date"}),
                        on=[camera_col, "_date"], how="left")
        out["is_daylight"] = ((dt >= out["sunrise"]) & (dt <= out["sunset"])).astype("boolean")
        out.loc[out["sunrise"].isna(), "is_daylight"] = pd.NA      # no sun data for that day

    cal = _read("calendar_daily.csv", parse_dates=["date"])
    if cal is not None:
        out = out.merge(cal.rename(columns={"date": "_date"}), on="_date", how="left")

    wu = _wunderground_hourly()
    if wu is not None and "wu_station" in out:
        out = out.merge(wu.rename(columns={"hour": "_hour"}), on=["wu_station", "_hour"], how="left")

    return out.drop(columns=["_hour", "_date"])


if __name__ == "__main__":
    s = build_camera_static()
    print(s.drop(columns=[c for c in s.columns if c.startswith("osm_n_road") or c.startswith("osm_nearest")]).head())