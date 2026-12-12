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
COUNT_SOURCES = {
    "Fine-tuned (yolo26m)": ROOT / "yolo_out_ft" / "yolo_counts.csv",
}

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
COLORS = {"main": "#76D064", "second": "#d87497", "reference": "#9c9c9c"}
# fixed colour per vehicle type (same everywhere)
VEHICLE_COLORS = {"car": "#54bdd2", "motorcycle": "#eb8b66", "bus": "#54c9b5", "truck": "#cc6ebb"}
# one-hue scale for "how much" (heatmaps, weekly map): darker = less, brighter = more
SEQ = ["#482aa4", "#543cdc", "#7669e6", "#aa94dc", "#bdb6f8"]
SEQ_DARK_HIGH = SEQ[::-1]  # heatmaps: light = low, dark = high
# traffic levels only (🚦 map); always shown with a label and dot size too, never colour alone
TRAFFIC = {"Light": "#69B45A", "Moderate": "#e0923f", "Heavy": "#dc3131"}
MAP_STYLE = "carto-darkmatter"

# ---- added: names used by app.py / views / data.py but missing here ----
FONT = "Source Sans Pro, sans-serif"
CAMERA_MARKER = "#ffffff"
NIGHT_HELP = "Day / Night comes from sunrise and sunset times (Open-Meteo) at each image's timestamp."
NIGHT_WARNING = "{share:.0%} of the filtered images are at night. Night counts are likely too low (poor visibility)."
NIGHT_SHADE_LABEL = "Night"
PLACE_GROUPS = {
    "Shopping & food": ["mall", "supermarket", "market", "food"],
    "Education": ["school", "university"],
    "Health": ["hospital"],
    "Religion": ["place_of_worship"],
    "Transport": ["train_station", "bus_stop", "parking", "fuel"],
}
PLACE_GROUP_COLORS = {
    "Shopping & food": "#eb8b66", "Education": "#54bdd2", "Health": "#dc3131",
    "Religion": "#e0c85a", "Transport": "#cc6ebb", "Other": "#9c9c9c",
}
