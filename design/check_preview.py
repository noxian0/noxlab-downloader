"""Local Windows transfer check. Pillow is only needed to capture images."""

import ctypes
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import threading
import time
from urllib.parse import quote
from unittest.mock import patch

from PIL import ImageGrab

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import downloader


class MediaHandler(SimpleHTTPRequestHandler):
    available = False

    def do_GET(self):
        if not self.available:
            self.send_error(404)
        else:
            super().do_GET()

    def copyfile(self, src, dst):
        try:
            while block := src.read(32768):
                dst.write(block)
                time.sleep(0.045)
        except (ConnectionResetError, ConnectionAbortedError, BrokenPipeError):
            pass

    def log_message(self, *_):
        pass


def capture(app, name):
    app.update_idletasks()
    hwnd = ctypes.windll.user32.GetParent(app.winfo_id())
    from ctypes.wintypes import RECT, POINT

    rect = RECT()
    ctypes.windll.dwmapi.DwmFlush()
    assert (
        ctypes.windll.dwmapi.DwmGetWindowAttribute(
            hwnd, 9, ctypes.byref(rect), ctypes.sizeof(rect)
        )
        == 0
    )
    for x in (rect.left + 16, rect.right - 16):
        for y in (rect.top + 16, rect.bottom - 16):
            visible = ctypes.windll.user32.WindowFromPoint(POINT(x, y))
            assert ctypes.windll.user32.GetAncestor(visible, 2) == hwnd, (
                "Preview is obscured"
            )
    shot = ImageGrab.grab(
        bbox=(rect.left, rect.top, rect.right, rect.bottom), all_screens=True
    )
    shot.save(ROOT / "design" / (name + ".png"))


def exercise(app, url, work):
    yield lambda: app.winfo_viewable()
    capture(app, "idle")
    app.url_var.set(url)
    app.download_button.invoke()
    yield lambda: not app.busy
    app.update_idletasks()
    assert app.stage.get() == "Failed" and app.retry_button.winfo_viewable()
    MediaHandler.available = True
    app.retry_button.invoke()
    yield lambda: not app.busy or app.bar["value"] > 1
    assert app.busy, "The engine completed without reporting progress."
    app.stop_button.invoke()
    yield lambda: not app.busy
    assert app.stage.get() == "Stopped"
    app.retry_button.invoke()
    yield lambda: not app.busy or 28 < app.bar["value"] < 95
    assert app.busy, "Retry finished before reporting progress."
    assert app.metrics[0].get() != "\u2014" and "Studio" in app.filename.get()
    capture(app, "downloading")
    app.geometry("595x460")
    yield lambda: app.winfo_width() == 595 and app.bar.winfo_width() < 560
    assert (
        app.bar.winfo_rooty() + app.bar.winfo_height()
        <= app.winfo_rooty() + app.winfo_height()
    )
    capture(app, "compact")
    yield lambda: not app.busy
    app.update_idletasks()
    assert app.stage.get() == "Completed" and app.folder_button.winfo_viewable()
    with patch("os.startfile") as opening:
        app.folder_button.invoke()
        opening.assert_called_once_with((work / "downloads").resolve())
    out = Path(app.transfer_paths[-1])
    probe = Path(downloader.detect_ffmpeg()) / "ffprobe.exe"
    streams = json.loads(
        subprocess.check_output(
            [
                probe,
                "-v",
                "error",
                "-show_entries",
                "stream=codec_type,codec_name",
                "-of",
                "json",
                out,
            ]
        )
    )["streams"]
    assert {s["codec_type"] for s in streams} == {"audio", "video"}
    print("Completed", out.name, streams, flush=True)


def main():
    gui = runpy.run_path(str(ROOT / "NOXLAB_DOWNLOADER.pyw"))
    with tempfile.TemporaryDirectory(prefix="noxlab-preview-") as directory:
        work = Path(directory)
        source = work / "Studio Test Reel.mp4"
        subprocess.run(
            [
                Path(downloader.detect_ffmpeg()) / "ffmpeg.exe",
                "-v",
                "error",
                "-f",
                "lavfi",
                "-i",
                "testsrc2=size=854x480:rate=24",
                "-f",
                "lavfi",
                "-i",
                "sine=frequency=440",
                "-t",
                "12",
                "-c:v",
                "libx264",
                "-preset",
                "ultrafast",
                "-c:a",
                "aac",
                source,
            ],
            check=True,
        )
        with ThreadingHTTPServer(
            ("127.0.0.1", 0), partial(MediaHandler, directory=work)
        ) as server:
            threading.Thread(target=server.serve_forever, daemon=True).start()
            os.chdir(work)
            gui["set_windows_app_user_model_id"]()
            app = gui["DownloaderApp"]()
            app.download_dir = (work / "downloads").resolve()
            app.attributes("-topmost", True)
            task = exercise(
                app, f"http://127.0.0.1:{server.server_port}/{quote(source.name)}", work
            )
            ready = lambda: True
            failure = []
            deadline = time.monotonic() + 90

            def step():
                nonlocal ready
                try:
                    if time.monotonic() > deadline:
                        raise TimeoutError(app.stage.get())
                    if ready():
                        ready = next(task)
                    app.after(60, step)
                except StopIteration:
                    app.quit()
                except Exception as exc:
                    failure.append(exc)
                    print(app.output.get("1.0", "end"))
                    app.quit()

            app.after(450, step)
            try:
                app.mainloop()
            finally:
                app.destroy()
                server.shutdown()
                os.chdir(ROOT)
            if failure:
                raise failure[0]


if __name__ == "__main__":
    main()
