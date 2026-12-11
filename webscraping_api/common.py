"""Shared helpers: HTTP session, camera table, caching, CSV saving, name normalising."""
import json
import logging
import re
import sys

import numpy as np
import pandas as pd
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

import config

logging.basicConfig(level=logging.INFO, format="%(asctime)s  %(levelname)-7s %(message)s", datefmt="%H:%M:%S")
log = logging.getLogger("scrape")

FORCE = "--force" in sys.argv      # re-download even if a cached raw file exists


def get_date_range():
    if not config.START_DATE or not config.END_DATE:
        raise SystemExit("Set START_DATE and END_DATE in config.py first "
                         "(the date range of your images, 'YYYY-MM-DD').")
    return config.START_DATE, config.END_DATE


def make_session():
    s = requests.Session()
    s.headers.update({"User-Agent": config.USER_AGENT})
    retry = Retry(total=5, backoff_factor=2, status_forcelist=[429, 500, 502, 503, 504],
                  allowed_methods=["GET", "POST"])
    s.mount("https://", HTTPAdapter(max_retries=retry))
    return s


def load_cameras():
    cols = ["camera_id", "location", "location_en", "latitude", "longitude"]
    return pd.read_csv(config.CAMERA_CSV, encoding="utf-8-sig")[cols]


def save_csv(df, name):
    path = config.CLEAN_DIR / name
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(path, index=False, encoding="utf-8-sig")     # utf-8-sig so Excel shows Thai correctly
    log.info("saved %s  (%d rows, %d cols)", path.relative_to(config.ROOT), len(df), df.shape[1])
    return path


def read_json_cache(path):
    if path.exists() and not FORCE:
        return json.loads(path.read_text(encoding="utf-8"))
    return None


def write_json_cache(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def district_key(name):
    """'Khet Phaya Thai' / 'Phaya Thai District' / 'phaya thai' -> 'phayathai'."""
    s = re.sub(r"\[.*?\]|\(.*?\)", "", str(name).lower())
    s = re.sub(r"\b(khet|khwaeng|district|subdistrict|sub-district|amphoe)\b", "", s)
    s = re.sub(r"[^a-z0-9]", "", s)
    return config.DISTRICT_ALIASES.get(s, s)


def haversine_m(lat1, lon1, lat2, lon2):
    lat1, lon1, lat2, lon2 = map(np.radians, (lat1, lon1, lat2, lon2))
    a = np.sin((lat2 - lat1) / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2
    return 2 * 6371000 * np.arcsin(np.sqrt(a))
