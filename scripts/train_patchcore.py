"""Fit PatchCore on normal images for one product and camera setup."""
import argparse
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("normal_dir", type=Path)
    parser.add_argument("output", type=Path, help="New .ckpt file to create")
    parser.add_argument("--device", choices=["cpu", "cuda"], default="cpu")
    args = parser.parse_args()
    normal_dir = args.normal_dir.resolve()
    output = args.output.resolve()
    if not normal_dir.is_dir():
        parser.error("normal_dir must be an existing folder")
    files = sorted(p for p in normal_dir.rglob("*")
                   if p.is_file() and p.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp", ".bmp"})
    if len(files) < 5:
        parser.error("Provide at least five normal images. More varied examples are recommended.")
    if output.exists() or output.suffix.lower() != ".ckpt":
        parser.error("output must be a new .ckpt file")
    if any(part.startswith(".") for part in output.parent.parts):
        parser.error("Choose an output folder without hidden path components for Anomalib.")
    output.parent.mkdir(parents=True, exist_ok=True)

    from config import Settings
    from models.vision_cache import configure_vision_cache
    configure_vision_cache(Settings.from_env().data_dir)
    from anomalib.data import Folder
    from models.patchcore_engine import build_training_patchcore, make_patchcore_engine

    # Anomalib 2.0 ignores hidden paths and uppercase extensions. Stage copies
    # under predictable names, leaving the original reference images untouched.
    with TemporaryDirectory(prefix="patchcore-input-", dir=output.parent) as tmp:
        normal = Path(tmp) / "normal"
        normal.mkdir()
        for index, path in enumerate(files):
            copyfile(path, normal / f"{index:06d}{path.suffix.lower()}")
        data = Folder(name="product_reference", normal_dir=normal, test_split_mode="none",
                      val_split_mode="none", train_batch_size=4, eval_batch_size=1, num_workers=0)
        model = build_training_patchcore()
        engine = make_patchcore_engine(accelerator="gpu" if args.device == "cuda" else "cpu", devices=1,
            logger=False, enable_checkpointing=False, limit_val_batches=0, default_root_dir=str(output.parent))
        engine.fit(model=model, datamodule=data)
        engine.trainer.save_checkpoint(str(output))
    print("Saved", output)
    print("Calibrate a threshold using separate normal and defective validation images before grading.")


if __name__ == "__main__":
    main()
