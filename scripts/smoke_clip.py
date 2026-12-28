"""Benchmark local recognition and optionally render an inspection PDF."""
import argparse
from pathlib import Path
from time import perf_counter

from PIL import Image, ImageOps

from config import Settings
from inspection.vision_pipeline import inspect_vision_image
from models.clip_inspector import ClipInspector, confirmed_recognition
from reporting.pdf_generator import generate_pdf


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    parser.add_argument("--report", type=Path)
    parser.add_argument("--product")
    parser.add_argument("--manufacturer")
    parser.add_argument("--model-name")
    args = parser.parse_args()
    with Image.open(args.image) as source:
        image = ImageOps.exif_transpose(source).convert("RGB")
    settings = Settings.from_env()
    inspector = ClipInspector(settings)
    start = perf_counter()
    inspector.load()
    print(f"Model load: {perf_counter() - start:.2f} s")
    start = perf_counter()
    recognition = inspector.recognize(image)
    print(f"Warm recognition: {perf_counter() - start:.3f} s")
    print("Suggestions:", [(c.label, c.similarity) for c in recognition.candidates])
    if args.report:
        override = confirmed_recognition(args.product, args.manufacturer, args.model_name) if args.product else None
        result = inspect_vision_image(image, inspector, settings, recognition_override=override)
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_bytes(generate_pdf("smoke-test", "Local test", image, result))
        print("Report:", args.report)


if __name__ == "__main__":
    main()
