import asyncio
import json
import math
import threading
import time
from pathlib import Path

import uvicorn
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from .OverlaySettings import load_opacity


class OBSOverlay:
    def __init__(self, port=8765):
        self.port = port
        self.lock = threading.Lock()
        self.latest = None
        self.updated_at = 0.0
        self.opacity = load_opacity()
        self.app = FastAPI(
            docs_url=None,
            redoc_url=None,
            openapi_url=None,
        )

        @self.app.get("/")
        async def index():
            return FileResponse(
                Path(__file__).resolve().parents[1]
                / "overlay" / "index.html"
            )

        @self.app.websocket("/ws/gaze")
        async def gaze(ws: WebSocket):
            origin = ws.headers.get("origin")
            if origin != f"http://127.0.0.1:{self.port}":
                await ws.close(code=1008)
                return

            await ws.accept()
            previous = None
            last_settings_check = 0.0

            try:
                while True:
                    with self.lock:
                        sample = self.latest
                        updated_at = self.updated_at

                    if time.monotonic() - updated_at > 0.25:
                        sample = None

                    now = time.monotonic()

                    if now - last_settings_check >= 0.1:
                        self.opacity = load_opacity()
                        last_settings_check = now

                    message = json.dumps(
                        {"valid": sample is not None,
                         "position": sample,
                         "opacity": self.opacity}
                    )

                    if message != previous or sample is not None:
                        await ws.send_text(message)
                        previous = message

                    await asyncio.sleep(1 / 120)

            except WebSocketDisconnect:
                pass

        self.server = uvicorn.Server(
            uvicorn.Config(
                self.app,
                host="127.0.0.1",
                port=self.port,
                log_level="warning",
                access_log=False,
            )
        )

        self.thread = None

    def publish(self, x, y, width, height):
        if not (
            math.isfinite(x)
            and math.isfinite(y)
            and width > 0
            and height > 0
            and 0 <= x < width
            and 0 <= y < height
        ):
            self.clear()
            return

        with self.lock:
            self.latest = {
                "x": x / width,
                "y": y / height,
            }
            self.updated_at = time.monotonic()

    def clear(self):
        with self.lock:
            self.latest = None
            self.updated_at = 0.0

    def start(self):
        self.thread = threading.Thread(
            target=self.server.run,
            daemon=True,
        )
        self.thread.start()

        deadline = time.monotonic() + 10

        while not self.server.started:
            if not self.thread.is_alive():
                raise RuntimeError("OBS server failed to start")
            if time.monotonic() > deadline:
                self.stop()
                raise TimeoutError("OBS server startup timed out")
            time.sleep(0.05)

        print(f"OBS overlay: http://127.0.0.1:{self.port}/")

    def stop(self):
        self.clear()
        self.server.should_exit = True

        if self.thread:
            self.thread.join(timeout=5)
