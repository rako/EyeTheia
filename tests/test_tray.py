import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

sys.path.insert(
    0, str(Path(__file__).resolve().parents[1] / "src")
)

from tray import Launcher


@pytest.fixture
def launcher():
    obj = Launcher.__new__(Launcher)
    obj.connect_obs = MagicMock()
    obj.start_tracker = MagicMock()
    obj.stop_tracker = MagicMock()
    obj.ensure_obs = MagicMock()
    obj.set_state = MagicMock()
    obj.owns_stream = False
    return obj


def test_obs_readiness_success(launcher):
    client = launcher.connect_obs.return_value

    assert launcher.connect_ready_obs() is client

    client.get_stream_status.assert_called_once()
    client.get_input_list.assert_called_once()
    client.disconnect.assert_not_called()


def test_obs_not_ready_disconnects(launcher):
    client = launcher.connect_obs.return_value
    client.get_stream_status.side_effect = RuntimeError(
        "OBS not ready"
    )

    with pytest.raises(RuntimeError):
        launcher.connect_ready_obs()

    client.disconnect.assert_called_once()


def test_refresh_only_eyetheia_source(launcher):
    client = MagicMock()

    client.get_input_list.return_value.inputs = [
        {
            "inputName": "Game",
            "inputKind": "game_capture",
        },
        {
            "inputName": "EyeTheia",
            "inputKind": "browser_source",
        },
        {
            "inputName": "Other",
            "inputKind": "browser_source",
        },
    ]

    def settings(name):
        result = MagicMock()
        result.input_settings = {
            "url": (
                "http://127.0.0.1:8765/"
                if name == "EyeTheia"
                else "https://example.com/"
            )
        }
        return result

    client.get_input_settings.side_effect = settings

    with patch("tray.time.sleep"):
        launcher.refresh_overlay(client)

    client.press_input_properties_button.assert_called_once_with(
        "EyeTheia", "refreshnocache"
    )


def test_missing_overlay_prevents_refresh(launcher):
    client = MagicMock()
    client.get_input_list.return_value.inputs = []

    with pytest.raises(RuntimeError):
        launcher.refresh_overlay(client)


def test_startup_order(launcher):
    calls = []

    client = launcher.ensure_obs.return_value

    launcher.start_tracker.side_effect = (
        lambda: calls.append("tracker")
    )

    launcher.ensure_obs.side_effect = (
        lambda: calls.append("obs") or client
    )

    launcher.refresh_overlay = MagicMock(
        side_effect=lambda _: calls.append("refresh")
    )

    client.start_stream.side_effect = (
        lambda: calls.append("stream")
    )

    client.get_stream_status.side_effect = [
        MagicMock(output_active=False),
        MagicMock(output_active=True),
    ]

    launcher.start()

    assert calls == [
        "tracker", "obs", "refresh", "stream"
    ]
    assert launcher.owns_stream is True

    client.disconnect.assert_called_once()


def test_existing_stream_is_not_started_again(launcher):
    client = launcher.ensure_obs.return_value
    client.get_stream_status.return_value.output_active = True

    with pytest.raises(RuntimeError):
        launcher.start()

    client.start_stream.assert_not_called()
    assert launcher.owns_stream is False
    client.disconnect.assert_called_once()


def test_refresh_failure_prevents_streaming(launcher):
    client = launcher.ensure_obs.return_value
    client.get_stream_status.return_value.output_active = False

    launcher.refresh_overlay = MagicMock(
        side_effect=RuntimeError("Refresh failed")
    )

    with pytest.raises(RuntimeError):
        launcher.start()

    client.start_stream.assert_not_called()
    client.disconnect.assert_called_once()


def test_stop_owned_stream(launcher):
    launcher.owns_stream = True
    client = launcher.connect_obs.return_value

    client.get_stream_status.side_effect = [
        MagicMock(output_active=True),
        MagicMock(output_active=False),
    ]

    launcher.stop()

    client.stop_stream.assert_called_once()
    launcher.stop_tracker.assert_called_once()
    client.disconnect.assert_called_once()

    assert launcher.owns_stream is False


def test_stop_does_not_interrupt_unowned_stream(launcher):
    launcher.stop()

    launcher.connect_obs.assert_not_called()
    launcher.stop_tracker.assert_called_once()
