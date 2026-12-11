"""Open-Meteo historical weather API -> hourly weather + daily sunrise/sunset for every camera.

Outputs:
  external_data/clean/weather_openmeteo_hourly.csv   key: camera_id + hour
  external_data/clean/sun_openmeteo_daily.csv        key: camera_id + date
Note: the archive API lags a few days behind today, so the last days of a range may be empty.
"""
import time

import pandas as pd

import common
import config
from common import log

API = "https://archive-api.open-meteo.com/v1/archive"
HOURLY = ["temperature_2m", "relative_humidity_2m", "precipitation", "rain",
          "cloud_cover", "wind_speed_10m", "weather_code"]
DAILY = ["sunrise", "sunset", "precipitation_sum"]
RENAME = {"temperature_2m": "om_temp_c", "relative_humidity_2m": "om_humidity_pct",
          "precipitation": "om_precip_mm", "rain": "om_rain_mm", "cloud_cover": "om_cloud_pct",
          "wind_speed_10m": "om_wind_kmh", "weather_code": "om_weather_code",
          "precipitation_sum": "om_precip_day_mm"}


def fetch(session, cam, start, end):
    cache = config.RAW_DIR / "open_meteo" / f"cam{cam.camera_id}_{start}_{end}.json"
    data = common.read_json_cache(cache)
    if data is not None:
        return data
    params = dict(latitude=cam.latitude, longitude=cam.longitude, start_date=start, end_date=end,
                  hourly=",".join(HOURLY), daily=",".join(DAILY), timezone="Asia/Bangkok")
    r = session.get(API, params=params, timeout=60)
    r.raise_for_status()
    data = r.json()
    common.write_json_cache(cache, data)
    time.sleep(0.3)                                   # be polite
    return data


def main():
    start, end = common.get_date_range()
    session = common.make_session()
    hourly, daily = [], []
    for cam in common.load_cameras().itertuples():
        try:
            data = fetch(session, cam, start, end)
        except Exception as e:
            log.warning("camera %s failed: %s", cam.camera_id, e)
            continue
        h = pd.DataFrame(data["hourly"]).rename(columns={"time": "hour"})
        h["hour"] = pd.to_datetime(h["hour"])
        h.insert(0, "camera_id", cam.camera_id)
        h["om_grid_lat"], h["om_grid_lon"] = data["latitude"], data["longitude"]   # actual grid cell used
        hourly.append(h)

        d = pd.DataFrame(data["daily"]).rename(columns={"time": "date"})
        d["date"] = pd.to_datetime(d["date"])
        d["sunrise"], d["sunset"] = pd.to_datetime(d["sunrise"]), pd.to_datetime(d["sunset"])
        d.insert(0, "camera_id", cam.camera_id)
        daily.append(d)
        log.info("camera %s ok (%d hourly rows)", cam.camera_id, len(h))

    if not hourly:
        raise SystemExit("No data collected - check your network / date range.")
    common.save_csv(pd.concat(hourly).rename(columns=RENAME), "weather_openmeteo_hourly.csv")
    common.save_csv(pd.concat(daily).rename(columns=RENAME), "sun_openmeteo_daily.csv")


if __name__ == "__main__":
    main()
