"""Run a real Qwen inspection on one image. This can download large model files."""
import argparse
from pathlib import Path
from config import Settings
from inspection.inspection_pipeline import inspect_image
from models.qwen_inspector import QwenInspector
from preprocessing.image_utils import decode_image


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    parser.add_argument("--output", type=Path, help="Write structured JSON to this new file")
    args = parser.parse_args()
    settings = Settings.from_env()
    if args.image.stat().st_size > settings.max_upload_bytes:
        parser.error("Image exceeds the upload size limit")
    image = decode_image(args.image.read_bytes(), settings.max_upload_bytes)
    inspector = QwenInspector(settings)
    inspector.load()
    result = inspect_image(image, inspector, settings)
    if args.output:
        with args.output.open("x", encoding="utf-8") as stream:
            stream.write(result.model_dump_json(indent=2))
    else:
        print(result.model_dump_json(indent=2))


if __name__ == "__main__":
    main()
