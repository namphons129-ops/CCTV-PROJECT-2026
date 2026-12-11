"""Scrape Wikipedia for Bangkok district data.

Step A: 'List of districts of Bangkok' table -> population, #subdistricts, postal code, Thai name,
        centroid lat/lon (the list page has NO area column).
Step B: each district's own page ('<Name> District') -> area in km2 (infobox), so we can get density.

Outputs:
  external_data/clean/districts_wikipedia.csv   key: district_key (also district_en)
  external_data/raw/wikipedia/...               saved HTML pages (cached) + the untouched list table
"""
import re
import time
from io import StringIO

import pandas as pd

import common
import config
from common import log

LIST_URL = "https://en.wikipedia.org/wiki/List_of_districts_of_Bangkok"
WIKI = "https://en.wikipedia.org/wiki/"
# Page titles differ between districts (e.g. "Sai Mai district", "Chom Thong district, Bangkok")
URL_SUFFIXES = ["_District", "_district", "_district,_Bangkok", "_District,_Bangkok"]
RAW = config.RAW_DIR / "wikipedia"


def flat(col):
    if isinstance(col, tuple):
        col = " ".join(dict.fromkeys(str(c) for c in col if not str(c).startswith("Unnamed")))
    col = re.sub(r"\[.*?\]", "", str(col))
    return re.sub(r"-\s+", "", col).strip().lower()          # 'Popu- lation' -> 'population'


def to_number(x):
    s = re.sub(r"\[.*?\]|\(.*?\)", "", str(x)).replace(",", "")
    m = re.search(r"-?\d+(\.\d+)?", s)
    return float(m.group()) if m else float("nan")


def get_html(session, url, cache):
    if cache.exists() and not common.FORCE:
        return cache.read_text(encoding="utf-8")
    r = session.get(url, timeout=60)
    r.raise_for_status()
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(r.text, encoding="utf-8")
    time.sleep(0.5)
    return r.text


def parse_area_km2(html):
    """Infobox text looks like 'Area • Total 42.123 km2 (16.264 sq mi)'."""
    text = re.sub(r"<[^>]+>", " ", html).replace("&#160;", " ").replace("\xa0", " ")
    text = re.sub(r"\s+", " ", text)
    m = re.search(r"Area\s*[•·]?\s*Total\s*([\d,]+(?:\.\d+)?)\s*km", text)
    return float(m.group(1).replace(",", "")) if m else float("nan")


def fetch_area(session, name):
    """Try each URL variant; accept the first page whose infobox area is plausible for a Bangkok khet."""
    n = name.replace(" ", "_")
    for suffix in URL_SUFFIXES:
        cache = RAW / "districts" / (f"{name}.html" if suffix == "_District" else f"{name}{suffix}.html")
        try:
            area = parse_area_km2(get_html(session, WIKI + n + suffix, cache))
        except Exception:
            continue
        if 1 < area < 400:               # rejects empty parses and same-named districts elsewhere (e.g. Chiang Mai)
            return area
    return float("nan")


def read_list(html):
    for t in pd.read_html(StringIO(html)):
        t = t.copy()
        t.columns = [flat(c) for c in t.columns]
        cols = list(t.columns)
        if any("district" in c for c in cols) and any("population" in c for c in cols) and len(t) >= 40:
            return t
    raise SystemExit("Could not find the district table - open the page and adjust read_list() "
                     "in 02_districts_wikipedia.py.")


def col(table, *keys):
    return next((c for c in table.columns if all(k in c for k in keys)), None)


def main():
    session = common.make_session()
    table = read_list(get_html(session, LIST_URL, RAW / "list_of_districts_of_bangkok.html"))
    RAW.mkdir(parents=True, exist_ok=True)
    table.to_csv(RAW / "districts_table_raw.csv", index=False, encoding="utf-8-sig")
    log.info("list table columns: %s", list(table.columns))

    name_c = col(table, "district")
    out = pd.DataFrame({"district_en": table[name_c].astype(str).str.replace(r"\[.*?\]|\(.*?\)", "", regex=True).str.strip()})
    out["district_key"] = out["district_en"].map(common.district_key)
    out["thai_name"] = table[col(table, "thai")] if col(table, "thai") else None
    out["population"] = table[col(table, "population")].map(to_number)
    out["n_subdistricts"] = table[col(table, "subdistricts")].map(to_number) if col(table, "subdistricts") else float("nan")
    out["postal_code"] = table[col(table, "postal")] if col(table, "postal") else None
    out["map_number"] = table[col(table, "map")] if col(table, "map") else None
    out["centroid_lat"] = table[col(table, "latitude")].map(to_number) if col(table, "latitude") else float("nan")
    out["centroid_lon"] = table[col(table, "longitude")].map(to_number) if col(table, "longitude") else float("nan")

    is_real = pd.to_numeric(out["map_number"], errors="coerce").notna()      # footer/total rows have none
    if (~is_real).any():
        log.info("dropping non-district rows: %s", out.loc[~is_real, "district_en"].tolist())
    out = out[is_real].reset_index(drop=True)

    out["area_km2"] = [fetch_area(session, name) for name in out["district_en"]]
    out["area_source"] = out["area_km2"].map(lambda a: "wikipedia_page" if pd.notna(a) else None)
    for key, area in config.DISTRICT_AREA_OVERRIDES.items():
        mask = (out["district_key"] == key) & out["area_km2"].isna()
        out.loc[mask, "area_km2"] = area
        out.loc[mask, "area_source"] = "manual_override"
    out["density_per_km2"] = out["population"] / out["area_km2"]

    if len(out) != 50:
        log.warning("expected 50 districts, got %d", len(out))
    miss = out.loc[out["area_km2"].isna(), "district_en"].tolist()
    if miss:
        log.warning("area not found for %d districts (fill by hand or check the page): %s", len(miss), miss)
    cols = ["district_key", "district_en", "thai_name", "population", "area_km2", "density_per_km2",
            "n_subdistricts", "postal_code", "map_number", "centroid_lat", "centroid_lon", "area_source"]
    common.save_csv(out[cols], "districts_wikipedia.csv")


if __name__ == "__main__":
    main()
