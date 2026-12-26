import json
import ctypes
import os
import subprocess
import threading
import traceback
import time
import urllib.request
from pathlib import Path

import obsws_python as obs
import pystray
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
PYTHON = ROOT / ".venv" / "Scripts" / "python.exe"
LOCAL = ROOT / ".eyetheia"

OBS_EXE = (
    Path(os.environ["ProgramFiles"])
    / "obs-studio" / "bin" / "64bit" / "obs64.exe"
)

OBS_CONFIG = (
    Path(os.environ["APPDATA"])
    / "obs-studio" / "plugin_config"
    / "obs-websocket" / "config.json"
)

CREATE_NO_WINDOW = 0x08000000


class Launcher:
    def __init__(self):
        self.lock = threading.Lock()
        self.tracker = None
        self.owns_stream = False
        self.state = "stopped"

        self.icon = pystray.Icon(
            "EyeTheia",
            self.make_icon("gray"),
            "EyeTheia: Stopped",
            menu=pystray.Menu(
                pystray.MenuItem(
                    "Start / Stop",
                    self.toggle,
                    default=True,
                ),
                pystray.MenuItem(
                    "Filter settings",
                    self.settings,
                ),
                pystray.MenuItem("Opacity settings", self.opacity_settings),
                pystray.MenuItem(
                    "Recalibrate",
                    self.calibrate,
                ),
                pystray.MenuItem(
                    "Exit",
                    self.exit,
                ),
            ),
        )

    @staticmethod
    def make_icon(color):
        image = Image.new("RGBA", (64, 64))
        draw = ImageDraw.Draw(image)
        draw.ellipse(
            (5, 5, 59, 59),
            fill=color,
            outline="white",
            width=3,
        )
        draw.ellipse((23, 23, 41, 41), fill="white")
        return image

    def set_state(self, state, color, title):
        self.state = state
        self.icon.icon = self.make_icon(color)
        self.icon.title = f"EyeTheia: {title}"

    def notify(self, message):
        try:
            self.icon.notify(message, "EyeTheia")
        except Exception:
            pass

    def connect_obs(self):
        config = json.loads(
            OBS_CONFIG.read_text(encoding="utf-8-sig")
        )
        return obs.ReqClient(
            host="127.0.0.1",
            port=int(config.get("server_port", 4455)),
            password=config.get("server_password", ""),
            timeout=5,
        )


    def connect_ready_obs(self):
        client = self.connect_obs()

        try:
            client.get_stream_status()
            client.get_input_list()
            return client

        except Exception:
            try:
                client.disconnect()
            except Exception:
                pass

            raise

    def ensure_obs(self):
        try:
            return self.connect_ready_obs()
        except Exception:
            pass

        running = subprocess.check_output(
            ["tasklist", "/FI", "IMAGENAME eq obs64.exe"],
            creationflags=CREATE_NO_WINDOW,
        )

        if b"obs64.exe" not in running.lower():
            shell = ctypes.windll.shell32.ShellExecuteW
            shell.argtypes = [
                ctypes.c_void_p,
                ctypes.c_wchar_p,
                ctypes.c_wchar_p,
                ctypes.c_wchar_p,
                ctypes.c_wchar_p,
                ctypes.c_int,
            ]
            shell.restype = ctypes.c_void_p

            result = shell(
                None,
                "open",
                str(OBS_EXE),
                None,
                str(OBS_EXE.parent),
                1,
            )

            if not result or result <= 32:
                raise RuntimeError(
                    f"OBS startup failed: {result}"
                )

        deadline = time.monotonic() + 45

        while time.monotonic() < deadline:
            try:
                return self.connect_ready_obs()
            except Exception:
                time.sleep(1)

        raise RuntimeError("OBS connection timed out")

    @staticmethod
    def overlay_ready():
        try:
            with urllib.request.urlopen(
                "http://127.0.0.1:8765/",
                timeout=1,
            ) as response:
                return response.status == 200
        except Exception:
            return False

    def start_tracker(self):
        if self.overlay_ready():
            raise RuntimeError("Overlay server already running")

        LOCAL.mkdir(exist_ok=True)

        with open(LOCAL / "tracker.log", "w", encoding="utf-8") as log:
            self.tracker = subprocess.Popen(
                [
                    str(PYTHON),
                    "-u",
                    "src/main.py",
                    "--obs",
                    "--headless",
                ],
                cwd=ROOT,
                stdout=log,
                stderr=subprocess.STDOUT,
                creationflags=CREATE_NO_WINDOW,
            )

        deadline = time.monotonic() + 45

        while time.monotonic() < deadline:
            if self.tracker.poll() is not None:
                raise RuntimeError("Tracker exited unexpectedly")

            if self.overlay_ready():
                time.sleep(2)

                if self.tracker.poll() is None:
                    return

                raise RuntimeError("Tracker stopped during startup")

            time.sleep(0.5)

        raise RuntimeError("Tracker startup timed out")

    def stop_tracker(self):
        if self.tracker is not None:
            if self.tracker.poll() is None:
                self.tracker.terminate()
                try:
                    self.tracker.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    self.tracker.kill()
                    self.tracker.wait()

            self.tracker = None


    def refresh_overlay(self, client):
        refreshed = 0

        for source in client.get_input_list().inputs:
            if source.get("inputKind") != "browser_source":
                continue

            name = source["inputName"]
            settings = client.get_input_settings(name).input_settings

            if settings.get("url", "").rstrip("/") != "http://127.0.0.1:8765":
                continue

            client.press_input_properties_button(
                name,
                "refreshnocache",
            )

            refreshed += 1

        if refreshed == 0:
            raise RuntimeError("EyeTheia browser source not found")

        time.sleep(2)

    def start(self):
        self.set_state("starting", "orange", "Starting")

        self.start_tracker()
        client = self.ensure_obs()

        try:
            if client.get_stream_status().output_active:
                raise RuntimeError("OBS is already streaming")

            self.refresh_overlay(client)

            client.start_stream()
            self.owns_stream = True

            deadline = time.monotonic() + 20

            while time.monotonic() < deadline:
                if client.get_stream_status().output_active:
                    self.set_state("running", "green", "Streaming")
                    return

                time.sleep(0.5)

            raise RuntimeError("Stream startup timed out")

        finally:
            client.disconnect()

    def stop(self):
        self.set_state("stopping", "orange", "Stopping")

        if self.owns_stream:
            client = self.connect_obs()

            try:
                if client.get_stream_status().output_active:
                    client.stop_stream()

                deadline = time.monotonic() + 20

                while client.get_stream_status().output_active:
                    if time.monotonic() >= deadline:
                        raise RuntimeError("Stream stop timed out")

                    time.sleep(0.5)

                self.owns_stream = False

            finally:
                client.disconnect()

        self.stop_tracker()
        self.set_state("stopped", "gray", "Stopped")

    def toggle(self, icon=None, item=None):
        threading.Thread(
            target=self.toggle_worker,
            daemon=True,
        ).start()

    def toggle_worker(self):
        if not self.lock.acquire(blocking=False):
            return

        try:
            if self.state == "running" or self.owns_stream:
                self.stop()
            else:
                self.start()

        except Exception as exc:
            LOCAL.mkdir(exist_ok=True)
            with open(LOCAL / "tray-error.log", "a", encoding="utf-8") as log:
                traceback.print_exc(file=log)
            if not self.owns_stream:
                self.stop_tracker()

            self.set_state("error", "red", "Error")
            self.notify(str(exc))

        finally:
            self.lock.release()

    def interactive(self, calibrate=False):
        if not self.lock.acquire(blocking=False):
            return

        try:
            if self.state not in ("stopped", "error") or self.owns_stream:
                self.notify("Stop streaming first")
                return

            if self.overlay_ready():
                self.notify("Overlay server already running")
                return

            args = [str(PYTHON), "src/main.py", "--obs"]

            if calibrate:
                args.append("--calibrate")

            process = subprocess.Popen(
                args,
                cwd=ROOT,
                creationflags=CREATE_NO_WINDOW,
            )

            process.wait()

        finally:
            self.lock.release()


    def opacity_settings(self, icon=None, item=None):
        process = getattr(self, "opacity_process", None)

        if process is not None and process.poll() is None:
            return

        self.opacity_process = subprocess.Popen(
            [
                str(PYTHON),
                "src/opacity_settings.py",
            ],
            cwd=ROOT,
            creationflags=CREATE_NO_WINDOW,
        )

    def settings(self, icon=None, item=None):
        threading.Thread(
            target=self.interactive,
            daemon=True,
        ).start()

    def calibrate(self, icon=None, item=None):
        threading.Thread(
            target=self.interactive,
            args=(True,),
            daemon=True,
        ).start()

    def exit(self, icon=None, item=None):
        if not self.lock.acquire(blocking=False):
            self.notify("Operation in progress")
            return

        try:
            self.stop()
            self.icon.stop()

        except Exception as exc:
            LOCAL.mkdir(exist_ok=True)
            with open(LOCAL / "tray-error.log", "a", encoding="utf-8") as log:
                traceback.print_exc(file=log)
            self.set_state("error", "red", "Error")
            self.notify(str(exc))

        finally:
            self.lock.release()

    def monitor(self):
        while True:
            time.sleep(2)

            if not self.lock.acquire(blocking=False):
                continue

            try:
                if self.state != "running":
                    continue

                tracker_alive = (
                    self.tracker is not None
                    and self.tracker.poll() is None
                )

                if not tracker_alive or not self.overlay_ready():
                    self.stop()
                    self.set_state("error", "red", "Tracker stopped")
                    self.notify("Tracker failed. Streaming stopped.")
                    continue

                client = self.connect_obs()

                try:
                    active = client.get_stream_status().output_active
                finally:
                    client.disconnect()

                if not active:
                    self.owns_stream = False
                    self.stop_tracker()
                    self.set_state("stopped", "gray", "Stopped")

            except Exception:
                self.set_state("error", "red", "Connection error")
                self.notify("Check OBS streaming status manually.")

            finally:
                self.lock.release()

    def run(self):
        threading.Thread(
            target=self.monitor,
            daemon=True,
        ).start()

        self.icon.run()


if __name__ == "__main__":
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateMutexW.argtypes = [
        ctypes.c_void_p,
        ctypes.c_int,
        ctypes.c_wchar_p,
    ]
    kernel32.CreateMutexW.restype = ctypes.c_void_p
    kernel32.CloseHandle.argtypes = [ctypes.c_void_p]

    mutex = kernel32.CreateMutexW(
        None, False, "Local\\EyeTheiaTray"
    )
    error = ctypes.get_last_error()

    if not mutex:
        raise ctypes.WinError(error)

    if error == 183:
        kernel32.CloseHandle(mutex)
        raise SystemExit(0)

    try:
        Launcher().run()
    finally:
        kernel32.CloseHandle(mutex)
