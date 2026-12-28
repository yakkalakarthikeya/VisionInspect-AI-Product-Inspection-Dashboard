"""Anomalib engine adapter that avoids Windows directory symlinks."""


def build_training_patchcore():
    """Build a checkpoint-ready model with verified torchvision ResNet weights."""
    from anomalib.models import Patchcore
    from torchvision.models import ResNet18_Weights

    # Load the pretrained backbone once during training. Saved checkpoints
    # contain its weights and can be restored without a network download.
    model = Patchcore(backbone="resnet18", layers=["layer2", "layer3"], pre_trained=False,
                      num_neighbors=1, coreset_sampling_ratio=0.1,
                      pre_processor=Patchcore.configure_pre_processor(center_crop_size=(256, 256)),
                      post_processor=False, evaluator=False, visualizer=False)
    target = model.model.feature_extractor.feature_extractor
    source = ResNet18_Weights.DEFAULT.get_state_dict(progress=True, check_hash=True)
    state = target.state_dict()
    for key in state:
        if key in source:
            state[key] = source[key]
        elif not key.endswith("num_batches_tracked"):
            raise ValueError("Pretrained ResNet is missing " + key)
    target.load_state_dict(state, strict=True)
    return model


def make_patchcore_engine(**kwargs):
    from anomalib.engine import Engine

    class LocalEngine(Engine):
        def _setup_anomalib_callbacks(self):
            # Checkpoints are saved explicitly by the training script.
            # Anomalib otherwise adds a checkpoint callback even when disabled.
            return None

        def _setup_workspace(self, *args, **options):
            # Anomalib 2.0 fit requests a versioned directory with a symlink.
            # Use a normal directory so Windows users need no elevated privileges.
            options["versioned_dir"] = False
            return super()._setup_workspace(*args, **options)

    return LocalEngine(**kwargs)
