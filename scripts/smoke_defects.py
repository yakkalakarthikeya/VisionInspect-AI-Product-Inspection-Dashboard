"""Exercise the YOLO and PatchCore adapters with temporary synthetic data."""
from pathlib import Path
from tempfile import TemporaryDirectory
from config import Settings
from models.vision_cache import configure_vision_cache


def main():
    settings = Settings.from_env()
    configure_vision_cache(settings.data_dir)
    import numpy as np
    import torch
    from PIL import Image
    from ultralytics import YOLO
    from anomalib.data import Folder
    from models.patchcore_engine import make_patchcore_engine
    from anomalib.models import Patchcore
    from models.defect_models import DefectModels, anomaly_overlay

    torch.set_num_threads(2)
    with TemporaryDirectory(prefix="stack-smoke-", dir=settings.data_dir) as tmp:
        root = Path(tmp)
        normals = root / "normal"
        normals.mkdir()
        rng = np.random.default_rng(32)
        for i in range(6):
            array = rng.integers(80, 160, (256, 256, 3), dtype=np.uint8)
            Image.fromarray(array).save(normals / f"{i}.png")
        image = Image.open(normals / "0.png").convert("RGB")
        yolo = YOLO("yolo11n.yaml")
        with torch.no_grad():
            for branch in yolo.model.model[-1].cv3:
                branch[-1].bias.fill_(3.0)
        weights = root / "synthetic.pt"
        torch.save({"model": yolo.model, "train_args": {}}, weights)
        models = DefectModels("cpu")
        detections = models.detect(image, weights, 0.5)
        assert detections and all(b[0] < b[2] and b[1] < b[3] for _, _, b in detections)
        print("YOLO adapter completed:", len(detections), "synthetic predictions", flush=True)

        data = Folder(name="smoke", normal_dir=normals, test_split_mode="none", val_split_mode="none",
                      train_batch_size=2, eval_batch_size=1, num_workers=0)
        model = Patchcore(backbone="resnet18", layers=["layer2", "layer3"], pre_trained=False,
                          num_neighbors=1, coreset_sampling_ratio=0.1,
                          pre_processor=Patchcore.configure_pre_processor(center_crop_size=(256, 256)), post_processor=False,
                          evaluator=False, visualizer=False)
        engine = make_patchcore_engine(accelerator="cpu", devices=1, logger=False, enable_checkpointing=False,
                        enable_progress_bar=False, limit_val_batches=0, default_root_dir=str(root))
        engine.fit(model=model, datamodule=data)
        checkpoint = root / "synthetic.ckpt"
        engine.trainer.save_checkpoint(str(checkpoint))
        score, heat = models.anomaly(image, checkpoint)
        overlay = anomaly_overlay(image, heat, max(score, 0.01))
        print("PatchCore adapter completed:", round(score, 4), heat.shape, bool(overlay), flush=True)
    print("Synthetic smoke test passed.", flush=True)


if __name__ == "__main__":
    main()
