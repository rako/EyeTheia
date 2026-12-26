import json
import math
import os
from pathlib import Path

SETTINGS_PATH = (
    Path(__file__).resolve().parents[2]
    / ".eyetheia" / "overlay.json"
)


def load_opacity():
    try:
        data = json.loads(
            SETTINGS_PATH.read_text(encoding="utf-8")
        )
        value = float(data.get("opacity", 0.5))

        if math.isfinite(value):
            return max(0.0, min(1.0, value))

    except (OSError, ValueError, TypeError, AttributeError):
        pass

    return 0.5


def save_opacity(value):
    value = float(value)

    if not math.isfinite(value):
        raise ValueError("Invalid opacity")

    value = max(0.0, min(1.0, value))

    SETTINGS_PATH.parent.mkdir(
        parents=True, exist_ok=True
    )

    temp = SETTINGS_PATH.with_suffix(".tmp")

    temp.write_text(
        json.dumps({"opacity": value}, indent=2),
        encoding="utf-8",
    )

    os.replace(temp, SETTINGS_PATH)
