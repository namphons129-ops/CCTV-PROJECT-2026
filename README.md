# 🚦 Bangkok CCTV Traffic Analysis

Detecting and counting vehicles in **60,000+ images from 100 Bangkok road CCTV cameras**, then explaining traffic patterns by time, weather and location in an interactive Streamlit dashboard with an AI chatbot.

> Data Science final project (2190513), Chulalongkorn University, 2026

<img width="2880" height="1508" alt="image" src="https://github.com/user-attachments/assets/4f42ddd9-4ccc-491d-9fdd-367d0522bd16" />
Link to dashboard:     https://cctv-project-2026-ar3cx8sapiknatdsveeqfa.streamlit.app/

## Highlights

- **Fine-tuned YOLO object detection**: cleaned mislabeled images in Roboflow, then fine-tuned YOLO26m with Ultralytics on Google Colab
- **Data enrichment**: joined every image with hourly weather, nearby places from OpenStreetMap and district population data
- **7-tab Streamlit dashboard**: overview, map, time patterns, weather, locations, per-camera explorer and model comparison
- **MCP chatbot**: a FastMCP server exposes the data as 10 tools, which an LLM on Groq calls to answer questions in English or Thai

## Model results

Evaluated on a hand-labeled test set (27 images, 355 vehicles):

| Model | Precision | Recall | mAP50 | Count error (MAE per image) |
|---|---|---|---|---|
| YOLO11s (pretrained) | 0.85 | 0.37 | 0.37 | 7.33 |
| YOLO26m (pretrained) | 0.81 | 0.47 | 0.49 | 5.59 |
| **YOLO26m (fine-tuned)** | **0.81** | **0.71** | **0.59** | **2.26** |

Fine-tuning raised recall from 0.47 to 0.71 and cut the per-image counting error by about 60%, mostly by catching motorcycles the pretrained model missed (motorcycle AP50: 0.13 → 0.73).

**Known limitation:** the model was trained on daylight frames, so it undercounts vehicles at night. The dashboard warns about this and lets you filter to daytime images.

## Tech stack

Python · Ultralytics YOLO · Roboflow · pandas · NumPy · Streamlit · Plotly · FastMCP · Groq API

## Data

| Source | What it adds |
|---|---|
| Bangkok road CCTV images | ~61,000 frames from 100 cameras (`cctv_images/`) |
| Open-Meteo | Hourly temperature, rain, humidity, wind, cloud cover |
| Weather Underground | Weather condition labels |
| OpenStreetMap | Malls, schools, bus stops, traffic lights, road types near each camera |
| District statistics | Population and population density |

Everything is merged into `images_clean.csv` (stored with Git LFS), one row per image.

## Project structure

```
cctv_images/            raw CCTV frames, one folder per camera
external_data/clean/    OpenStreetMap places near each camera
yolo_out_ft/            vehicle counts per image from the fine-tuned model
images_clean.csv        merged image-level dataset (Git LFS)
dashboard/
  app.py                Streamlit entry point (sidebar filters + tabs)
  config.py             paths and settings
  data.py               loading and merging
  mcp_server.py         FastMCP server with 10 data tools
  views/                one file per dashboard tab, plus the chat pop-up
  assets/               model evaluation and training results
```

## Run it locally

```bash
git lfs install
git clone https://github.com/namphons129-ops/CCTV-PROJECT-2026.git
cd CCTV-PROJECT-2026
pip install -r requirements.txt
streamlit run dashboard/app.py
```

Or open the repo in **GitHub Codespaces**: the dev container installs everything and starts the dashboard automatically.

**Chatbot (optional):** add a free Groq API key to `.streamlit/secrets.toml`:

```toml
GROQ_API_KEY = "gsk_..."
```

To try the MCP server on its own: `fastmcp dev dashboard/mcp_server.py`

## Team
- **Manassanan Sotanapun**: Web scraping, YOLO labeling and fine-tuning, Streamlit dashboard, MCP chatbot
- **Chonlakorn Na Ranong**: EDA, Web scraping, Dashboard design, Presentation slides
- **Nyi Lynn Htet**: EDA, Final data insights, Video scripting, Presentation slides
