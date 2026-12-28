"""Run a real Florence-2 inspection without saving a dashboard history entry."""
import argparse
from pathlib import Path
from config import Settings
from preprocessing.image_utils import decode_image
from models.florence_inspector import FlorenceInspector
from inspection.vision_pipeline import inspect_vision_image


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    parser.add_argument("--profile", default=None)
    args = parser.parse_args()
    settings = Settings.from_env()
    image = decode_image(args.image.read_bytes(), settings.max_upload_bytes)
    inspector = FlorenceInspector(settings)
    result = inspect_vision_image(image, inspector, settings, args.profile, on_stage=print)
    print("Product:", result.recognition.product_name)
    print("Caption:", result.recognition.uncertainty)
    print("Grade:", result.assessment.grade)
    print("Findings:", len(result.findings))
    for note in result.analysis.notes:
        print("Note:", note)


if __name__ == "__main__":
    main()
