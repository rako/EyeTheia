import sys
import json
from pathlib import Path
from unittest.mock import MagicMock

import torch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from utils.OneEuroTuner import OneEuroTuner
from tracker.GazeTracker import GazeTracker


def test_filter_settings_saved(tmp_path):
    tuner = OneEuroTuner.__new__(OneEuroTuner)
    tuner.settings_path = tmp_path / "settings.json"

    tuner.save_settings((150, 1.5, 0.42, 1.0))

    saved = json.loads(tuner.settings_path.read_text())
    assert saved == {
        "freq": 150,
        "mincutoff": 1.5,
        "beta": 0.42,
        "dcutoff": 1.0,
    }
    assert not tuner.settings_path.with_suffix(".tmp").exists()


def test_prediction_does_not_log_gaze():
    tracker = GazeTracker.__new__(GazeTracker)
    tracker.device = torch.device("cpu")
    tracker.model = MagicMock()
    tracker.model.return_value = torch.tensor([[1.0, 2.0]])
    tracker.logger = MagicMock()

    image = torch.randn(1, 3, 224, 224)
    grid = torch.randn(1, 25, 25)

    tracker.predict_gaze(image, image, image, grid)

    tracker.logger.log_data.assert_not_called()
