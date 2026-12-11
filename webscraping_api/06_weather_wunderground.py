"""Wunderground daily history pages -> half-hourly airport observations (Playwright).

The page builds its observation table with JavaScript, so plain `requests` sees nothing.
We open each (station, date) page in headless Chromium and read the rendered table.

Usage:  python 06_weather_wunderground.py            (headless)
        python 06_weather_wunderground.py --headed   (watch the browser, good for debugging)
        python 06_weather_wunderground.py --debug    (load ONE page, save screenshot/HTML, print what is on it)
Resumable: every page is cached to external_data/raw/wunderground/{station}_{date}.csv.
Output: external_data/clean/weather_wunderground_obs.csv   key: station + datetime
"""
import random
import re
import sys
import time

import pandas as pd
from playwright.sync_api import sync_playwright

import common
import config
from common import log

HEADED = "--headed" in sys.argv
DEBUG = "--debug" in sys.argv
RAW = config.RAW_DIR / "wunderground"

# Reads every <table> on the page: headers + body rows as text.
EXTRACT_JS = """() => Array.from(document.querySelectorAll('table')).map(t => ({
    headers: Array.from(t.querySelectorAll('thead th')).map(e => e.innerText.trim()),
    rows: Array.from(t.querySelectorAll('tbody tr')).map(tr =>
        Array.from(tr.querySelectorAll('td')).map(td => td.innerText.trim()))}))"""

def map_header(header):
    """Page header text -> (clean column name, unit kind); tolerant of small wording changes."""
    h = header.lower().strip()
    if h.startswith("temp"):   return "wu_temp_c", "temp"
    if h.startswith("dew"):    return "wu_dewpoint_c", "temp"
    if h.startswith("humid"):  return "wu_humidity_pct", "raw"
    if "gust" in h:            return "wu_gust_kmh", "speed"
    if "speed" in h:           return "wu_wind_kmh", "speed"
    if h.startswith("press"):  return "wu_pressure_hpa", "pressure"
    if h.startswith("precip"): return "wu_precip_mm", "precip"
    if h.startswith("cond"):   return "wu_condition", "text"
    if h == "wind":            return "wu_wind_dir", "text"
    return None


def find_obs_table(tables):
    """The hourly observation table: has a 'Time' and a 'Temperature' column and some rows."""
    for t in tables:
        h = [x.lower().strip() for x in t["headers"]]
        if any(x.startswith("time") for x in h) and any(x.startswith("temp") for x in h) and t["rows"]:
            return t
    return None


def scrape_day(page, station, date):
    page.goto(config.WU_URL.format(station=station, date=date), wait_until="domcontentloaded", timeout=60_000)
    deadline = time.time() + 45
    while time.time() < deadline:
        t = find_obs_table(page.evaluate(EXTRACT_JS))
        if t:
            rows = [r for r in t["rows"] if len(r) == len(t["headers"])]
            df = pd.DataFrame(rows, columns=t["headers"])
            df.insert(0, "station", station)
            df.insert(1, "date", date)
            return df
        page.evaluate("window.scrollBy(0, 800)")          # the table can be lazy-loaded below the fold
        page.wait_for_timeout(1000)
    raise TimeoutError("observation table did not appear")


def collect(start, end):
    RAW.mkdir(parents=True, exist_ok=True)
    dates = [d.strftime("%Y-%m-%d") for d in pd.date_range(start, end)]
    todo = [(s, d) for s in config.WU_STATIONS for d in dates
            if common.FORCE or not (RAW / f"{s}_{d}.csv").exists()]
    log.info("%d pages to scrape (%d already cached)", len(todo), len(dates) * len(config.WU_STATIONS) - len(todo))
    failed = []
    if todo:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=not HEADED)
            ctx = browser.new_context(locale="en-US", timezone_id="Asia/Bangkok",
                                      viewport={"width": 1366, "height": 900})
            page = ctx.new_page()
            streak = 0                                          # consecutive failed pages
            for station, date in todo:
                ok = False
                for attempt in (1, 2):
                    try:
                        scrape_day(page, station, date).to_csv(RAW / f"{station}_{date}.csv", index=False)
                        log.info("%s %s ok", station, date)
                        ok = True
                        break
                    except Exception as e:
                        log.warning("%s %s attempt %d failed: %s", station, date, attempt, str(e)[:120])
                        time.sleep(5)
                streak = 0 if ok else streak + 1
                if not ok:
                    failed.append(f"{station}_{date}")
                if streak >= 3:
                    log.error("3 pages in a row failed - stopping. Run with --debug to see what the page "
                              "shows, then adjust scrape_day().")
                    break
                time.sleep(random.uniform(2, 4))              # polite delay
            browser.close()
    if failed:
        log.warning("failed pages (re-run to retry): %s", failed)


def debug_one(date):
    """Load a single page in a visible browser and report what is actually on it."""
    out_dir = config.RAW_DIR / "wunderground_debug"
    out_dir.mkdir(parents=True, exist_ok=True)
    station = next(iter(config.WU_STATIONS))
    url = config.WU_URL.format(station=station, date=date)
    seen = []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=False)
        ctx = browser.new_context(locale="en-US", timezone_id="Asia/Bangkok", viewport={"width": 1366, "height": 900})
        page = ctx.new_page()

        def on_response(resp):
            if "json" in resp.headers.get("content-type", "") or "api.weather.com" in resp.url:
                seen.append((resp.status, re.sub(r"(apiKey=)[^&]+", r"\1***", resp.url)[:180]))
        page.on("response", on_response)
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=60_000)
        except Exception as e:
            print("goto failed:", str(e)[:200])
        for _ in range(12):                                # scroll down slowly so lazy content loads
            page.evaluate("window.scrollBy(0, 800)")
            page.wait_for_timeout(1500)
        page.screenshot(path=str(out_dir / "screenshot.png"), full_page=True)
        (out_dir / "page.html").write_text(page.content(), encoding="utf-8")
        info = page.evaluate("""() => ({title: document.title, url: location.href,
            tables: Array.from(document.querySelectorAll('table')).map(t => ({
                headers: Array.from(t.querySelectorAll('th')).map(e => e.innerText.trim()).slice(0, 12),
                n_rows: t.querySelectorAll('tbody tr').length})),
            n_role_rows: document.querySelectorAll('[role=row]').length,
            body_start: document.body.innerText.slice(0, 500)})""")
        browser.close()
    print("\n===== DEBUG REPORT (copy everything from here) =====")
    print("url   :", url)
    print("final :", info["url"])
    print("title :", info["title"])
    print("tables:", info["tables"])
    print("role=row elements:", info["n_role_rows"])
    print("page text starts with:\n", info["body_start"])
    print("JSON / api responses:")
    for status, u in seen[:25]:
        print("  ", status, u)
    print("saved:", out_dir / "screenshot.png", "and page.html")
    print("===== END =====")


def convert(kind, text):
    m = re.match(r"\s*(-?\d+(?:\.\d+)?)\s*(.*)", str(text).replace(",", ""))   # "1,010 hPa" -> 1010
    if not m:
        return None
    v, unit = float(m.group(1)), m.group(2)
    if kind == "temp":
        return (v - 32) * 5 / 9 if "F" in unit else v
    if kind == "speed":
        return v * 1.609344 if "mph" in unit else v * 3.6 if "m/s" in unit else v
    if kind == "pressure":
        return v * 33.8639 if "in" in unit else v
    if kind == "precip":
        return v * 25.4 if "in" in unit else v
    return v


def clean_all():
    files = sorted(RAW.glob("*_*.csv"))
    if not files:
        raise SystemExit("No Wunderground pages cached - nothing to clean.")
    raw = pd.concat((pd.read_csv(f, dtype=str) for f in files), ignore_index=True)
    time_col = next(c for c in raw.columns if c.lower().startswith("time"))
    out = pd.DataFrame({"station": raw["station"]})
    out["datetime"] = pd.to_datetime(raw["date"] + " " + raw[time_col], format="%Y-%m-%d %I:%M %p", errors="coerce")
    for header in raw.columns:
        mapped = map_header(header)
        if mapped and mapped[0] not in out:                 # first matching column wins
            col, kind = mapped
            out[col] = raw[header] if kind == "text" else raw[header].map(lambda t, k=kind: convert(k, t))
    out = out.dropna(subset=["datetime"]).sort_values(["station", "datetime"])
    common.save_csv(out, "weather_wunderground_obs.csv")


if __name__ == "__main__":
    if DEBUG:
        debug_one(common.get_date_range()[0])
    else:
        collect(*common.get_date_range())
        clean_all()