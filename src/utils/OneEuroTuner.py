# -*- coding: utf-8 -*-

"""
:mod:`OneEuroTuner` module
=========================

This module provides a lightweight OpenCV-based user interface to dynamically
tune the parameters of One Euro Filters during runtime.

It allows real-time adjustment of:
- freq
- mincutoff
- beta
- dcutoff

Default values match the EyeTheia runtime configuration:
freq = 150 Hz
mincutoff = 1.5
beta = 0.02
dcutoff = 1.0

:author: Pather Stevenson
:date: January 2026
"""

import cv2
import json
import os
import math
from pathlib import Path


def _clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


def load_filter_settings(settings_path: Path) -> dict:
    settings = {
        "freq": 150,
        "mincutoff": 1.5,
        "beta": 0.02,
        "dcutoff": 1.0,
    }

    try:
        if settings_path.is_file():
            saved = json.loads(
                settings_path.read_text(encoding="utf-8")
            )
            loaded = {
                key: float(saved.get(key, value))
                for key, value in settings.items()
            }
            if not all(math.isfinite(v) for v in loaded.values()):
                raise ValueError("Non-finite filter settings")
            settings = loaded
    except (OSError, ValueError, TypeError, AttributeError, OverflowError):
        print("Invalid filter settings. Using defaults.")


    return {
        "freq": int(_clamp(settings["freq"], 1, 150)),
        "mincutoff": round(_clamp(settings["mincutoff"], 0.01, 5.0) * 100) / 100,
        "beta": round(_clamp(settings["beta"], 0.0, 1.0) * 1000) / 1000,
        "dcutoff": round(_clamp(settings["dcutoff"], 0.01, 5.0) * 100) / 100,
    }


class OneEuroTuner:
    """
    OpenCV UI for tuning OneEuroFilter parameters in real time.
    """

    def __init__(self, window_name: str):

        self.window_name = window_name
        self._last_params = None

        cv2.namedWindow(self.window_name, cv2.WINDOW_NORMAL)
        cv2.resizeWindow(self.window_name, 560, 220)

        self.settings_path = (
            Path(__file__).resolve().parents[2]
            / ".eyetheia" / "settings.json"
        )

        settings = load_filter_settings(self.settings_path)

        cv2.createTrackbar(
            "freq (Hz)", self.window_name,
            int(_clamp(settings["freq"], 1, 150)),
            150, lambda x: None
        )
        cv2.createTrackbar(
            "mincutoff x100", self.window_name,
            round(_clamp(settings["mincutoff"], 0.01, 5.0) * 100),
            500, lambda x: None
        )
        cv2.createTrackbar(
            "beta x1000", self.window_name,
            round(_clamp(settings["beta"], 0.0, 1.0) * 1000),
            1000, lambda x: None
        )
        cv2.createTrackbar(
            "dcutoff x100", self.window_name,
            round(_clamp(settings["dcutoff"], 0.01, 5.0) * 100),
            500, lambda x: None
        )

    def save_settings(self, params):
        settings = dict(zip(
            ("freq", "mincutoff", "beta", "dcutoff"),
            params
        ))

        try:
            self.settings_path.parent.mkdir(
                parents=True, exist_ok=True
            )
            temp = self.settings_path.with_suffix(".tmp")
            temp.write_text(
                json.dumps(settings, indent=2),
                encoding="utf-8"
            )
            os.replace(temp, self.settings_path)
        except OSError as exc:
            print(f"Settings save failed: {exc}")

    def read(self) -> tuple[float, float, float, float]:

        freq = _clamp(
            cv2.getTrackbarPos("freq (Hz)", self.window_name),
            1,
            150,
        )

        mincutoff = _clamp(
            cv2.getTrackbarPos("mincutoff x100", self.window_name) / 100.0,
            0.01,
            5.0,
        )

        beta = _clamp(
            cv2.getTrackbarPos("beta x1000", self.window_name) / 1000.0,
            0.0,
            1.0,
        )

        dcutoff = _clamp(
            cv2.getTrackbarPos("dcutoff x100", self.window_name) / 100.0,
            0.01,
            5.0,
        )

        return freq, mincutoff, beta, dcutoff

    def update_filters(self, filter_x, filter_y) -> tuple[float, float, float, float]:

        try:
            params = self.read()
        except cv2.error:
            if self._last_params is None:
                raise
            return self._last_params
        freq, mincutoff, beta, dcutoff = params

        if params != self._last_params:

            filter_x.setParameters(
                freq=freq,
                mincutoff=mincutoff,
                beta=beta,
                dcutoff=dcutoff,
            )
            filter_y.setParameters(
                freq=freq,
                mincutoff=mincutoff,
                beta=beta,
                dcutoff=dcutoff,
            )

            self._last_params = params
            self.save_settings(params)

        return params