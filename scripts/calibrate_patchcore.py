"""Score held-out images with a PatchCore checkpoint for threshold selection."""
import argparse
import csv
from pathlib import Path
import numpy as np
from models.defect_models import DefectModels


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkpoint", type=Path)
    parser.add_argument("images", type=Path, help="Held-out normal or defective images")
    parser.add_argument("--output", type=Path, required=True, help="New CSV file")
    args = parser.parse_args()
    from PIL import Image
    paths = sorted(p for p in args.images.rglob("*") if p.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp", ".bmp"})
    if not paths:
        parser.error("No images found")
    from config import Settings
    from models.vision_cache import configure_vision_cache
    configure_vision_cache(Settings.from_env().data_dir)
    models = DefectModels("cpu")
    scores = []
    with args.output.open("x", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(["image", "raw_anomaly_score"])
        for path in paths:
            with Image.open(path) as source:
                score, _ = models.anomaly(source.convert("RGB"), args.checkpoint)
            scores.append(score)
            writer.writerow([str(path), score])
    print("Score percentiles:", np.percentile(scores, [50, 90, 95, 99]).round(4))
    print("Compare separate normal and defective sets to choose a threshold. Percentiles alone do not validate it.")


if __name__ == "__main__":
    main()
