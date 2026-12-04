# Bangkok CCTV Traffic Dashboard

```
conda activate dsde
cd "C:\Users\namph\OneDrive\Desktop\CCTV PROJECT 2026"
streamlit run dashboard/app.py
```
Needs `streamlit` and `plotly` (already used by the old `app.py`).

## Layout
```
dashboard/
  app.py          sidebar (counts source + filters), title, tabs
  config.py       paths, COUNT_SOURCES, constants  <- edit here
  data.py         load images_clean.csv + counts, per-camera table (plain pandas)
  views/          one file per tab, each has render(f, ctx)
    overview.py  map_view.py  time_patterns.py  weather.py
    locations.py camera.py
```

## Add-ons
**ROI-filtered counts.** Write `yolo_out_ft/yolo_counts_roi.csv` with the same columns as
`yolo_counts.csv` (`path, person, bicycle, car, motorcycle, bus, truck, n_vehicles`; missing
classes are fine). It then shows up in the sidebar "Counts source" and becomes the default.

**Another model / run.** Add a line to `COUNT_SOURCES` in `config.py`.

**New tab.** Create `views/my_tab.py` with `def render(f, ctx): ...` and add it to `TABS` in `app.py`.
`f` is the filtered image-level DataFrame. `ctx.df` is unfiltered, and `ctx.classes` holds the vehicle classes present.

## 💬 Ask the data (MCP chatbot)
`mcp_server.py` is a FastMCP server that exposes the data as 10 tools (`dataset_overview`, `find_cameras`,
`camera_stats`, `rank_cameras`, `hourly_profile`, `day_of_week_profile`, `weather_effect`,
`compare_districts`, `location_factors`, `nearby_places`). The floating 💬 button (bottom-right, every tab) opens a chat pop-up that connects to it as an MCP client and lets
a Groq model call the tools, then answer in English or Thai.

Setup (once):
```
pip install fastmcp groq
```
Put your key in `CCTV PROJECT 2026\.streamlit\secrets.toml`:
```
GROQ_API_KEY = "gsk_..."
```
(or `$env:GROQ_API_KEY="gsk_..."` in PowerShell before `streamlit run`, or paste it in the tab).
**Don't include secrets.toml in the project submission.**

Run the server on its own (Claude Desktop / MCP Inspector): `fastmcp dev dashboard/mcp_server.py`
