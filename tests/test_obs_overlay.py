import sys
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(
    0, str(Path(__file__).resolve().parents[1] / "src")
)

from utils import OverlaySettings
from utils.OBSOverlay import OBSOverlay


@pytest.fixture
def settings_path(tmp_path, monkeypatch):
    path = tmp_path / "overlay.json"
    monkeypatch.setattr(
        OverlaySettings, "SETTINGS_PATH", path
    )
    return path


def test_default_opacity(settings_path):
    assert OverlaySettings.load_opacity() == 0.5


@pytest.mark.parametrize("value", [0.0, 0.25, 0.5, 1.0])
def test_opacity_persistence(settings_path, value):
    OverlaySettings.save_opacity(value)

    assert OverlaySettings.load_opacity() == value
    assert json.loads(
        settings_path.read_text()
    ) == {"opacity": value}

    assert not settings_path.with_suffix(".tmp").exists()


@pytest.mark.parametrize(
    "value, expected",
    [(-1, 0.0), (2, 1.0)],
)
def test_opacity_clamping(settings_path, value, expected):
    OverlaySettings.save_opacity(value)
    assert OverlaySettings.load_opacity() == expected


@pytest.mark.parametrize(
    "content",
    ["invalid json", "null", '{"opacity": "invalid"}'],
)
def test_invalid_settings(settings_path, content):
    settings_path.write_text(content)
    assert OverlaySettings.load_opacity() == 0.5


def test_overlay_normalizes_coordinates():
    overlay = OBSOverlay()

    overlay.publish(960, 540, 1920, 1080)

    assert overlay.latest == {"x": 0.5, "y": 0.5}


@pytest.mark.parametrize(
    "x, y",
    [(-1, 0), (1920, 0), (0, 1080), (float("nan"), 0)],
)
def test_invalid_gaze_clears_overlay(x, y):
    overlay = OBSOverlay()

    overlay.publish(100, 100, 1920, 1080)
    overlay.publish(x, y, 1920, 1080)

    assert overlay.latest is None


def test_clear_overlay():
    overlay = OBSOverlay()

    overlay.publish(100, 100, 1920, 1080)
    overlay.clear()

    assert overlay.latest is None
    assert overlay.updated_at == 0.0


def test_server_is_local_only():
    overlay = OBSOverlay()
    assert overlay.server.config.host == "127.0.0.1"


def test_overlay_html():
    overlay = OBSOverlay()

    with TestClient(overlay.app) as client:
        response = client.get("/")

    assert response.status_code == 200
    assert "canvas.style.opacity" in response.text
    assert "/ws/gaze" in response.text


def test_websocket_gaze_and_opacity(settings_path):
    OverlaySettings.save_opacity(0.25)

    overlay = OBSOverlay()
    overlay.publish(960, 540, 1920, 1080)

    with TestClient(overlay.app) as client:
        with client.websocket_connect(
            "/ws/gaze",
            headers={"origin": "http://127.0.0.1:8765"},
        ) as ws:
            data = ws.receive_json()

            assert data["valid"] is True
            assert data["position"] == {
                "x": 0.5, "y": 0.5
            }
            assert data["opacity"] == 0.25
