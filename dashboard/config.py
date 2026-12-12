"""Paths and settings for the dashboard. Change things here, not in the views."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent  # the "CCTV PROJECT 2026" folder
IMAGES_CSV = ROOT / "images_clean.csv"
PLACES_CSV = ROOT / "external_data" / "clean" / "osm_nearby_places_long.csv"  # OSM places near each camera

# Vehicle-count files the sidebar "Counts source" can switch between.
# Only files that exist are offered, and the first existing one is the default.
#
# (A road-polygon ROI filter was tested and dropped: a visual spot check showed it
#  removed on-road vehicles, so the dashboard uses the unfiltered fine-tuned counts.)
# yolo_counts_dedup.csv = same counts with cross-label duplicate boxes removed (7_dedup_boxes.py);
# falls back to the raw yolo_counts.csv if the cleaned file isn't there.
_FT = ROOT / "yolo_out_ft" / "yolo_counts_dedup.csv"
COUNT_SOURCES = {
    "Fine-tuned (yolo26m)": _FT if _FT.exists() else ROOT / "yolo_out_ft" / "yolo_counts.csv",
}

# Night-time reliability warning (the fine-tuned model was trained on daylight frames only;
# night/glare frames were removed while labeling, so it misses vehicles after dark)
NIGHT_WARNING = ("**Vehicle counts are unreliable at night.** Low light and headlight glare make the model "
                 "miss vehicles, so night counts are too low: a drop after dark comes from the model, not "
                 "from real traffic. {share:.0%} of the images shown are at night. "
                 "Set **Daylight → Day** in the sidebar for reliable numbers.")
NIGHT_HELP = ("Counts are only reliable in daylight. At night the model misses many vehicles "
              "because of low visibility, so night counts are undercounted.")
NIGHT_SHADE_LABEL = "Night · undercounted"

VEHICLES = ["car", "motorcycle", "bus", "truck"]  # bicycles dropped: ~0 detections
COUNT_COLS = ["person", *VEHICLES, "n_vehicles"]
DOW_ORDER = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]

# Open-Meteo hourly precipitation (mm in that hour)
RAIN_BINS = [-0.01, 0, 1, 4, float("inf")]
RAIN_LABELS = ["No rain", "Light (≤1 mm/h)", "Moderate (1–4 mm/h)", "Heavy (>4 mm/h)"]

# Columns pulled from images_clean.csv (plus every osm_n_* / osm_nearest_* column)
IMAGE_COLS = {
    "path", "camera_id", "timestamp", "hour", "day_name", "is_daylight",
    "location", "location_en", "latitude", "longitude",
    "district_en", "district_density_per_km2", "district_population",
    "om_temp_c", "om_humidity_pct", "om_precip_mm", "om_is_raining", "om_wet_road_likely",
    "om_wind_kmh", "om_cloud_pct", "wu_condition", "is_holiday", "brightness",
}

# OSM categories: (singular, plural) labels
CAT_LABELS = {
    "mall": ("mall", "malls"), "supermarket": ("supermarket", "supermarkets"), "market": ("market", "markets"),
    "food": ("food place", "food places"), "school": ("school", "schools"),
    "university": ("university", "universities"), "hospital": ("hospital", "hospitals"),
    "place_of_worship": ("temple / place of worship", "temples / places of worship"),
    "train_station": ("train station", "train stations"), "bus_stop": ("bus stop", "bus stops"),
    "parking": ("car park", "car parks"), "fuel": ("petrol station", "petrol stations"),
    "pedestrian_crossing": ("pedestrian crossing", "pedestrian crossings"),
    "traffic_signals": ("traffic light", "traffic lights"),
    "road_motorway": ("motorway", "motorway segments"), "road_trunk": ("trunk road", "trunk road segments"),
    "road_primary": ("primary road", "primary road segments"),
    "road_secondary": ("secondary road", "secondary road segments"),
    "road_tertiary": ("tertiary road", "tertiary road segments"),
    "road_residential": ("residential street", "residential street segments"),
    "road_unclassified": ("minor road", "minor road segments"),
}
# categories treated as "places" (listed by name); roads/crossings/signals are excluded
PLACE_CATS = ["mall", "supermarket", "market", "food", "school", "university", "hospital",
              "place_of_worship", "train_station", "bus_stop", "parking", "fuel"]

# ---- colours (dark theme; validated for colour-blind separation) ----
# main = the data / group A, second = group B in a two-group comparison, reference = context line ("all cameras")
# place types grouped into 3 for the district place map (more colours can't be told apart on a map)
PLACE_GROUPS = {
    "Shops & food": ["mall", "supermarket", "market", "food"],
    "Transport": ["train_station", "bus_stop", "parking", "fuel"],
    "Schools, health & temples": ["school", "university", "hospital", "place_of_worship"],
}
PLACE_GROUP_COLORS = {"Shops & food": "#e76624", "Transport": "#338ced", "Schools, health & temples": "#00a888"}
CAMERA_MARKER = "#ffffff"
COLORS = {"main": "#3bb273", "second": "#8f6ff0", "reference": "#9c9c9c"}
# fixed colour per vehicle type (same everywhere)
VEHICLE_COLORS = {"car": "#338ced", "motorcycle": "#e76624", "bus": "#009e73", "truck": "#cc79a7"}
# one-hue scale for "how much" (heatmaps, weekly map): darker = less, brighter = more
SEQ = ["#482aa4", "#543cdc", "#7669e6", "#aa94dc", "#bdb6f8"]
SEQ_DARK_HIGH = SEQ[::-1]  # heatmaps: light = low, dark = high
# traffic levels only (🚦 map); always shown with a label and dot size too, never colour alone
TRAFFIC = {"Light": "#3bb273", "Moderate": "#d99a2b", "Heavy": "#e05252"}
MAP_STYLE = "carto-darkmatter"
FONT = "Inter, sans-serif"  # chart text; matches the page font in .streamlit/config.toml
