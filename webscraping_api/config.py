"""Settings for the external-data collection scripts.

SETUP (once):
    pip install -r requirements.txt
    playwright install chromium

RUN ORDER (from inside the scraping/ folder):
    python 01_weather_openmeteo.py      # weather + sunrise/sunset per camera (API)
    python 02_districts_wikipedia.py    # district area/population (scrape)
    python 03_camera_district.py        # camera -> district (needs 02)
    python 04_osm_nearby_places.py      # nearby places + roads per camera (API)
    python 05_calendar_holidays.py      # holidays / weekday flags
    python 06_weather_wunderground.py   # Playwright, slowest -> run last
    python merge_external.py            # builds camera-level table

Add --force to any script to ignore cached raw files and re-download.
Outputs:  external_data/clean/*.csv   (analysis-ready)
          external_data/raw/...       (untouched API/HTML responses, for reproducibility)
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent      # project folder holding cctv_info.csv
CAMERA_CSV = ROOT / "cctv_info.csv"
RAW_DIR = ROOT / "external_data" / "raw"
CLEAN_DIR = ROOT / "external_data" / "clean"

# >>> MUST SET: the date range of your images (from your raw-data insights), "YYYY-MM-DD"
START_DATE = "2026-05-01"
END_DATE = "2026-11-01"

# Nominatim / Overpass ask for an identifying User-Agent. Put a real contact here.
USER_AGENT = "bangkok-cctv-ds-project/1.0 (university course project; contact: namphons129@gmail.com)"

# --- OpenStreetMap ---
OSM_RADIUS_M = 500            # "nearby" radius around each camera

# --- Wunderground (Playwright) ---
# station code -> (lat, lon). Each camera is matched to its nearest station in merge_external.py.
# VTBS = Suvarnabhumi, VTBD = Don Mueang. Open the URL once by hand to check the page exists.
WU_STATIONS = {"VTBS": (13.69, 100.75), "VTBD": (13.91, 100.61)}
WU_URL = "https://www.wunderground.com/history/daily/th/bangkok/{station}/date/{date}"

# --- rain / wet-road heuristic (used in merge_external.py) ---
RAIN_MM = 0.1                 # > this many mm in an hour counts as raining
WET_ROAD_WINDOW_H = 3         # road assumed wet if it rained in the last N hours

# --- manual fixes ---
# If 03_camera_district.py reports unmatched districts, map the OSM spelling to the Wikipedia
# spelling here. Use lowercase letters+digits only, e.g. {"bangkholaem": "bangkholaem"}.
DISTRICT_ALIASES = {}
# Extra one-off holidays the `holidays` package may not know: {"2026-10-23": "Name"}
EXTRA_HOLIDAYS = {}
# Area (km2) used only when a district's Wikipedia page could not be parsed. Keys = district_key.
# These come from the Wikipedia infobox of each district page.
# Area (km2) used only when a district's Wikipedia page could not be parsed. Keys = district_key.
DISTRICT_AREA_OVERRIDES = {"chomthong": 26.265, "khannayao": 25.980, "saimai": 44.615}