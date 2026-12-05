"""
Builds the small files the "Model" tab reads (dashboard/assets/), so the app doesn't need the 100+ MB box files.

    conda activate dsde
    python dashboard/build_model_assets.py

Needs (project folder):
    images_clean.csv
    yolo_out/yolo_counts.csv, yolo_out/yolo_boxes.csv          pretrained yolo11s
    yolo_out_ft/yolo_counts.csv, yolo_out_ft/yolo_boxes.csv.gz pretrained -> fine-tuned yolo26m
    dashboard/assets/yolo26m_ft_training.csv                   results.csv from the Colab training run
Writes:
    dashboard/assets/model_summary.csv        avg per image by class, both models, all images + daytime only
    dashboard/assets/model_sample_images.csv  one random daytime image per camera (fixed seed)
    dashboard/assets/model_sample_boxes.csv   vehicle boxes for those images, both models
                                              (6_compare_models.py later replaces it with all 5 models)
"""
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as cfg  # noqa: E402

ROOT, ASSETS = cfg.ROOT, Path(__file__).resolve().parent / "assets"
VEH = cfg.VEHICLES  # car, motorcycle, bus, truck
MODELS = {"Pretrained (yolo11s)": ("yolo_out/yolo_counts_dedup.csv", "yolo_out/yolo_boxes.csv"),
          "Fine-tuned (yolo26m)": ("yolo_out_ft/yolo_counts_dedup.csv", "yolo_out_ft/yolo_boxes.csv.gz")}
# *_dedup.csv come from 7_dedup_boxes.py (duplicate boxes with different labels removed); raw files as fallback
SAMPLE_HOURS = range(9, 17)  # daytime only: both models are weak at night


def main():
    ASSETS.mkdir(exist_ok=True)
    img = pd.read_csv(ROOT / "images_clean.csv", usecols=["path", "camera_id", "hour", "is_daylight", "timestamp"])
    img["camera_id"] = img["camera_id"].astype(str)

    # 1) summary: average per image, by class, for both models on the same images
    rows = []
    counts = {}
    for name, (cpath, _) in MODELS.items():
        cfile = ROOT / cpath if (ROOT / cpath).exists() else ROOT / cpath.replace("_dedup", "")
        c = pd.read_csv(cfile, usecols=["path", *VEH]).drop_duplicates("path", keep="last")
        c["n_vehicles"] = c[VEH].sum(axis=1)
        counts[name] = img.merge(c, on="path", how="inner")
    common = set(counts[list(MODELS)[0]]["path"]) & set(counts[list(MODELS)[1]]["path"])
    for name, d in counts.items():
        d = d[d["path"].isin(common)]
        for scope, part in (("all", d), ("daytime", d[d["is_daylight"].astype(bool)])):
            for col in [*VEH, "n_vehicles"]:
                rows.append({"model": name, "scope": scope, "metric": col, "value": part[col].mean()})
            rows.append({"model": name, "scope": scope, "metric": "zero_vehicle_share",
                         "value": (part["n_vehicles"] == 0).mean()})
            rows.append({"model": name, "scope": scope, "metric": "images", "value": len(part)})
    pd.DataFrame(rows).to_csv(ASSETS / "model_summary.csv", index=False)

    # 2) sample: one random daytime image per camera, present in both runs
    day = img[img["hour"].isin(SAMPLE_HOURS) & img["path"].isin(common)]
    sample = day.groupby("camera_id", group_keys=False).sample(1, random_state=7).sort_values("camera_id")
    sample[["path", "camera_id", "timestamp"]].to_csv(ASSETS / "model_sample_images.csv", index=False)

    # 3) boxes for those images (vehicle classes only). Skipped if the file already exists, because
    #    6_compare_models.py writes a better version of it (all 5 models, same settings).
    if (ASSETS / "model_sample_boxes.csv").exists():
        print(f"summary rows {len(rows)}, sample images {len(sample)}; kept existing model_sample_boxes.csv")
        return
    keep = set(sample["path"])
    out = []
    for name, (_, bpath) in MODELS.items():
        for chunk in pd.read_csv(ROOT / bpath, chunksize=500_000):
            chunk = chunk[chunk["path"].isin(keep) & chunk["name"].isin(VEH)]
            if len(chunk):
                short = {"Pretrained (yolo11s)": "YOLO11s", "Fine-tuned (yolo26m)": "YOLO26m fine-tuned"}[name]
                out.append(chunk.assign(model=short)[["path", "model", "name", "conf", "x1", "y1", "x2", "y2"]])
    pd.concat(out).to_csv(ASSETS / "model_sample_boxes.csv", index=False)
    print(f"summary rows {len(rows)}, sample images {len(sample)}, boxes {sum(len(o) for o in out)}")


if __name__ == "__main__":
    main()
