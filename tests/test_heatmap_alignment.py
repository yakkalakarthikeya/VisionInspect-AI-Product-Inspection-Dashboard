from types import SimpleNamespace
import numpy as np
import pytest
from models.defect_models import restore_anomaly_map


class Resize:
    size = (256, 256)


class CenterCrop:
    size = (224, 224)


def test_center_crop_maps_back_to_full_image():
    processor = SimpleNamespace(transform=SimpleNamespace(transforms=[Resize(), CenterCrop()]))
    full = restore_anomaly_map(np.ones((224, 224), dtype=np.float32), processor)
    assert full.shape == (256, 256)
    assert full[16:240, 16:240].min() == 1
    assert full[:16].max() == 0
    assert full[:, :16].max() == 0


def test_unknown_preprocessing_is_not_misrepresented():
    with pytest.raises(ValueError, match="Unsupported"):
        restore_anomaly_map(np.ones((10, 10)), None)
