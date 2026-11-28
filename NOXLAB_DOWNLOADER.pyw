"""Windowed launcher for NoxLab Downloader."""

from __future__ import annotations

import copy
from collections import deque
import ctypes
import json
import os
from pathlib import Path
import subprocess
import threading
import webbrowser
import tkinter as tk
from tkinter import filedialog, messagebox

import downloader
from desktop_view import CORAL, MINT, DesktopView


APP_TITLE = "NoxLab Downloader"
APP_USER_MODEL_ID = "NoxLab.Downloader.App"
TROUBLESHOOT_URL = "https://github.com/noxian0/noxlab-downloader/blob/main/README.md#if-a-download-fails"

BROWSER_NAMES = {"chrome": "Google Chrome", "edge": "Microsoft Edge", "firefox": "Firefox",
                 "brave": "Brave", "opera": "Opera", "opera-gx": "Opera GX", "vivaldi": "Vivaldi"}


class DownloaderApp(DesktopView, tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title(APP_TITLE)
        w, h = (
            min(900, self.winfo_screenwidth() - 32),
            min(580, self.winfo_screenheight() - 80),
        )
        self.geometry(f"{w}x{h}")
        self.minsize(min(595, w), min(460, h))
        self.process: subprocess.Popen[str] | None = None
        self.busy = False
        self.transferring = False
        self.pending = deque()
        self.playlist_id = None
        self.playlist_total = None
        self.saved_entries = set()
        self.folder_pref = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "NoxLab" / "Downloader" / "download-folder.txt"
        self.download_dir = Path("downloads").resolve()
        try:
            saved = Path(self.folder_pref.read_text(encoding="utf-8").strip())
            if saved.is_absolute():
                self.download_dir = saved
        except (OSError, UnicodeError):
            pass

        self.asset_dir = Path(__file__).resolve().parent / "assets"
        self.icon_png = self.asset_dir / "downloader.png"
        self.icon_ico = self.asset_dir / "downloader.ico"
        self._window_icon: tk.PhotoImage | None = None
        self._native_icon_handles: list[int] = []
        self._apply_window_icon()
        self._apply_dark_title_bar()

        self._build_style()
        self._build_ui()
        self._update_format_choices()
        self._node_warning()
        self.after(250, self._refresh_window_chrome)

    def _refresh_window_chrome(self) -> None:
        self._apply_window_icon()
        self._apply_dark_title_bar()

    def _apply_window_icon(self) -> None:
        if self.icon_png.exists():
            try:
                if self._window_icon is None:
                    self._window_icon = tk.PhotoImage(file=str(self.icon_png))
                self.iconphoto(True, self._window_icon)
            except tk.TclError:
                self._window_icon = None
        if self.icon_ico.exists():
            try:
                self.iconbitmap(default=str(self.icon_ico))
                self.wm_iconbitmap(default=str(self.icon_ico))
            except tk.TclError:
                pass
        self._apply_native_windows_icon()

    def _apply_native_windows_icon(self) -> None:
        if os.name != "nt" or not self.icon_ico.exists():
            return
        try:
            hwnd = int(self.winfo_id())
            user32 = ctypes.windll.user32
            user32.LoadImageW.restype = ctypes.c_void_p
            user32.SendMessageW.restype = ctypes.c_void_p
            user32.GetParent.restype = ctypes.c_void_p
            image_icon = 1
            load_from_file = 0x00000010
            wm_seticon = 0x0080
            icon_small = 0
            icon_big = 1
            small = user32.LoadImageW(
                None, str(self.icon_ico), image_icon, 16, 16, load_from_file
            )
            big = user32.LoadImageW(
                None, str(self.icon_ico), image_icon, 32, 32, load_from_file
            )
            if small:
                user32.SendMessageW(hwnd, wm_seticon, icon_small, small)
                self._native_icon_handles.append(small)
            if big:
                user32.SendMessageW(hwnd, wm_seticon, icon_big, big)
                self._native_icon_handles.append(big)
            parent = user32.GetParent(hwnd)
            if parent:
                if small:
                    user32.SendMessageW(parent, wm_seticon, icon_small, small)
                if big:
                    user32.SendMessageW(parent, wm_seticon, icon_big, big)
        except Exception:
            pass

    def _apply_dark_title_bar(self, window=None) -> None:
        if os.name != "nt":
            return
        try:
            hwnd = ctypes.c_void_p((window or self).winfo_id())
            user32 = ctypes.windll.user32
            dwmapi = ctypes.windll.dwmapi
            user32.GetParent.restype = ctypes.c_void_p
            handles = [hwnd.value]
            parent = user32.GetParent(hwnd)
            if parent:
                handles.append(parent)

            dark_enabled = ctypes.c_int(1)
            caption_color = ctypes.c_int(0x141110)
            text_color = ctypes.c_int(0xD0D0D0)
            border_color = ctypes.c_int(0x3A3A3A)

            for handle in dict.fromkeys(handles):
                handle = ctypes.c_void_p(handle)
                for attribute in (20, 19):
                    dwmapi.DwmSetWindowAttribute(
                        handle,
                        attribute,
                        ctypes.byref(dark_enabled),
                        ctypes.sizeof(dark_enabled),
                    )
                for attribute, value in (
                    (35, caption_color),
                    (36, text_color),
                    (34, border_color),
                ):
                    dwmapi.DwmSetWindowAttribute(
                        handle, attribute, ctypes.byref(value), ctypes.sizeof(value)
                    )
        except Exception:
            pass

    def _update_format_choices(self) -> None:
        if self.mode_var.get() == "audio":
            values = downloader.AUDIO_FORMATS
            default = "mp3"
        else:
            values = downloader.VIDEO_FORMATS
            default = "mp4"
        self.format_box.configure(values=values)
        if self.format_var.get() not in values:
            self.format_var.set(default)
        self.resolution_box.configure(
            state="disabled" if self.mode_var.get() == "audio" else "readonly"
        )

    def _node_warning(self) -> None:
        if not downloader.detect_js_runtime("auto"):
            self.log(
                "Node.js LTS is recommended for YouTube. Use Install Node.js LTS if YouTube downloads fail.",
                "muted",
            )

    def _refresh_node_status(self) -> None:
        installed = "Node.js detected. " if downloader.detect_js_runtime("node") else ""
        self.node_status.set(
            installed + "Node.js LTS is recommended for YouTube downloads."
        )

    def log(self, text: str, tag: str | None = None) -> None:
        if text.lstrip().startswith("ERROR:"):
            self.last_error = text.strip()
            self.copy_error_button.configure(state="normal")
        self.output.configure(state="normal")
        self.output.insert("end", text + "\n", tag)
        self.output.configure(state="disabled")
        self.output.see("end")

    def clear_output(self) -> None:
        self.last_error = ""
        self.copy_error_button.configure(state="disabled")
        self.output.configure(state="normal")
        self.output.delete("1.0", "end")
        self.output.configure(state="disabled")

    def open_troubleshooting_guide(self):
        if not webbrowser.open(TROUBLESHOOT_URL):
            messagebox.showinfo("Troubleshooting guide", "Open README.md in the app folder and go to 'If A Download Fails'.", parent=self)

    def remind_about_browser(self, browser):
        name = BROWSER_NAMES.get(browser)
        if not name:
            return
        messagebox.showwarning(
            "Download failed | Browser cookies",
            f"Selected internet browser: {name}\n\n"
            "An open browser can lock its cookie database. Stay signed in, save your work, "
            "and fully exit the browser. Open Task Manager "
            "(Ctrl+Shift+Esc). If that browser is still running in the background, end its remaining "
            "browser processes, then click Retry in NoxLab.\n\n"
            "Already closed it? Check View output for the actual error; it may have a different cause.",
            parent=self,
        )

    def open_downloads(self, destination=None) -> None:
        folder = Path(destination) if destination else self.download_dir
        try:
            folder.mkdir(parents=True, exist_ok=True)
            os.startfile(folder)
        except OSError as error:
            messagebox.showerror(APP_TITLE, str(error), parent=self)

    def change_folder(self) -> None:
        chosen = filedialog.askdirectory(parent=self, title="Change download folder", initialdir=self.download_dir)
        if not chosen:
            return
        self.download_dir = Path(chosen).resolve()
        try:
            self.folder_pref.parent.mkdir(parents=True, exist_ok=True)
            self.folder_pref.write_text(str(self.download_dir), encoding="utf-8")
        except OSError:
            messagebox.showwarning(APP_TITLE, "Folder changed for this session only.", parent=self)

    def current_args(self) -> object:
        args = copy.copy(downloader.build_parser().parse_args([]))
        args.url = self.url_var.get().strip()
        args.output = str(self.download_dir)
        args.mode = self.mode_var.get()
        args.resolution = "best" if args.mode == "audio" else self.resolution_var.get()
        args.format = self.format_var.get()
        args.cookies_browser = self.cookies_var.get()
        args.proxy = self.proxy_var.get().strip() or None
        args.playlist = self.playlist_var.get()
        return args

    def set_running(self, running: bool, cancellable: bool = True) -> None:
        self.busy = running
        self.download_button.configure(
            text="Add to queue" if self.transferring else "\u2193   Download",
            state="disabled" if running and not self.transferring else "normal",
        )
        self.refresh_queue()
        self.update_button.configure(state="disabled" if running else "normal")
        self.node_button.configure(state="disabled" if running else "normal")
        self.stop_button.configure(
            state="normal" if running and cancellable else "disabled"
        )

    def start_download(self) -> None:
        if self.busy and not self.transferring:
            return
        args = self.current_args()
        if not args.url:
            messagebox.showwarning(APP_TITLE, "Paste a link first.")
            return
        if not downloader.full_ffmpeg_available():
            messagebox.showerror(APP_TITLE, downloader.ffmpeg_setup_message())
            self.log(downloader.ffmpeg_setup_message(), "error")
            return
        try:
            downloader.validate_args(args)
        except SystemExit:
            messagebox.showerror(APP_TITLE, "Invalid download options.")
            return

        self.url_var.set("")
        if self.transferring:
            self.pending.append(args)
            self.refresh_queue()
        else:
            self.begin_download(args)

    def refresh_queue(self):
        if not self.pending:
            self.queue_button.pack_forget()
            return
        count = len(self.pending)
        self.queue_button.configure(
            text=f"{count} queued" if self.busy else f"Next queued ({count})",
            state="disabled" if self.busy else "normal",
        )
        self.queue_button.pack(side="left", padx=8)

    def next_queued(self):
        if not self.busy and self.pending:
            self.begin_download(self.pending.popleft())

    def clear_downloads(self):
        self.url_var.set("")
        self.pending.clear()
        self.refresh_queue()
        if not self.busy:
            self.clear_help_alert()
            self.clear_metrics()
            self.transfer_actions()
            self.transfer_paths.clear()
            self.last_request = None
            self.reset_playlist()
            self.stage.set("Idle")
            self.state_label.configure(fg=MINT)
            self.status_var.set("Ready")
            self.filename.set("Waiting for a link")
        self.source_entry.focus_set()

    def reset_playlist(self):
        self.playlist_id = self.playlist_total = None
        self.saved_entries.clear()
        self.playlist_status.set("")

    def playlist_event(self, item, saved):
        index = item.get("playlist_index")
        if index is None:
            return  # A single-video URL can also be submitted with playlist mode on.
        playlist_id = item.get("playlist_id")
        if playlist_id != self.playlist_id:
            self.reset_playlist()
            self.playlist_id = playlist_id
        total = item.get("n_entries") or item.get("playlist_count")
        if isinstance(total, int):
            self.playlist_total = total
        if saved:
            self.saved_entries.add(index)
        total_label = self.playlist_total if self.playlist_total is not None else "?"
        self.playlist_status.set(f"Playlist: {len(self.saved_entries)} of {total_label} saved")

    def retry_download(self):
        if self.last_request is not None and not self.busy:
            self.begin_download(self.last_request)

    def begin_download(self, args):
        self.transferring = True
        self.reset_playlist()
        self.clear_help_alert()
        self.last_request = args
        self.transfer_paths.clear()
        self.cancelled = False
        self.clear_metrics()
        self.filename.set("Reading source link\u2026")
        self.stage.set("Connecting")
        self.state_label.configure(fg=MINT)
        self.transfer_actions(self.stop_button)
        self._start_process_ui("Downloading...")
        thread = threading.Thread(target=self._run_download, args=(args,), daemon=True)
        thread.start()

    def update_engine(self) -> None:
        if self.busy:
            return
        self.cancelled = False
        self._start_process_ui("Updating yt-dlp and TikTok browser support...")
        self.update_stop.pack(anchor="w", after=self.update_button, pady=(0, 8))
        thread = threading.Thread(target=self._run_update_engine, daemon=True)
        thread.start()

    def install_node(self) -> None:
        if self.busy:
            return
        self._start_process_ui(
            "Downloading Node.js LTS. Complete the installer window when it opens.",
            cancellable=False,
        )
        threading.Thread(target=self._run_install_node, daemon=True).start()

    def _run_install_node(self) -> None:
        result = self._run_process(downloader.node_install_command())
        available = downloader.detect_js_runtime("node")
        ok = result == 0 and available is not None
        if ok:
            message = "Node.js is ready. Retry your YouTube download."
        elif result == 0:
            message = "Installer finished, but Node.js was not detected. Restart Windows if requested, then reopen the app."
        else:
            message = "Node.js installation did not finish. Check the error above and try Install Node.js LTS again."

        def done() -> None:
            self._refresh_node_status()
            self._finish_process_ui(message, ok)

        self.after(0, done)

    def stop_download(self) -> None:
        self.cancelled = True
        self.stop_button.configure(state="disabled")
        if self.stop_button.winfo_ismapped():
            self.stage.set("Stopping")
        else:
            self.status_var.set("Stopping update...")
        if self.process is not None:
            self._stop_process(self.process)

    @staticmethod
    def _stop_process(process):
        if process.poll() is not None:
            return
        if os.name == "nt":
            # Windows venv launchers and FFmpeg can be children of the process we started.
            subprocess.run(
                ["taskkill.exe", "/PID", str(process.pid), "/T", "/F"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
        else:
            process.terminate()

    def _run_update_engine(self) -> None:
        command = downloader.update_engine_command()
        result = self._run_process(command)
        message = (
            "Update stopped."
            if self.cancelled
            else (
                "Update complete."
                if result == 0
                else f"Update failed. Exit code: {result}"
            )
        )
        self.after(
            0,
            lambda: self._finish_process_ui(
                message, result == 0 and not self.cancelled
            ),
        )

    def _run_download(self, args: object) -> None:
        output_dir = Path(args.output)
        try:
            command = downloader.build_download_command(args)
        except OSError as error:
            self.after(
                0, lambda message=str(error): self._download_start_failed(message, args.cookies_browser)
            )
            return
        # Only GUI telemetry differs from the command used by the CLI.
        template = (
            "download:NOXLAB_PROGRESS "
            "%(progress.{status,downloaded_bytes,total_bytes,total_bytes_estimate,speed,eta})j"
        )
        command[-1:-1] = [
            "--encoding",
            "utf-8",
            "--no-simulate",
            "--print",
            "before_dl:NOXLAB_FILE %(filename)j",
            "--print",
            "after_move:NOXLAB_SAVED %(filepath)j",
            "--progress-template",
            template,
        ]
        if args.playlist:
            fields = "%(.{playlist_id,playlist_index,n_entries,playlist_count})j"
            command[-1:-1] = ["--print", "before_dl:NOXLAB_ITEM " + fields,
                              "--print", "after_move:NOXLAB_ITEM_SAVED " + fields]
        result = self._run_process(command, transfer=True)

        def done() -> None:
            self.bar.stop()
            files = self.transfer_paths
            if self.cancelled:
                self.stage.set("Stopped")
                self.status_var.set("Stopped.")
                self.transfer_actions(self.retry_button)
            elif result == 0:
                self.stage.set("Completed")
                self.percent.set("100%")
                self.bar.configure(mode="determinate", value=100)
                self.metrics[1].set("\u2014")
                self.metrics[2].set("0:00")
                if files:
                    self.filename.set(Path(files[-1]).name)
                    self.stage.set(
                        "Completed"
                        if len(files) == 1
                        else f"Completed   /   {len(files)} files"
                    )
                else:
                    self.filename.set("Download finished")
                self.transfer_actions(self.folder_button)
                self.log("Done.", "ok")
                if files:
                    self.log("Saved to:", "ok")
                    for path in files:
                        self.log(f"  {path}", "ok")
                else:
                    self.log(f"Output folder: {output_dir.resolve()}", "ok")
                self.status_var.set("Done.")
            else:
                self.stage.set("Failed")
                self.flash_troubleshoot()
                self.state_label.configure(fg=CORAL)
                self.transfer_actions(self.retry_button)
                self.log(f"Download failed. Exit code: {result}", "error")
                for message in downloader.download_failure_help():
                    self.log(message, "error")
                self.status_var.set("Download failed.")
            self.transferring = False
            self.set_running(False)
            self.process = None
            if result == 0 and not self.cancelled:
                self.next_queued()
            elif not self.cancelled:
                self.remind_about_browser(args.cookies_browser)

        self.after(0, done)

    def _transfer_line(self, line):
        prefix, _, data = line.partition(" ")
        if prefix in ("NOXLAB_FILE", "NOXLAB_SAVED", "NOXLAB_PROGRESS", "NOXLAB_ITEM", "NOXLAB_ITEM_SAVED"):
            try:
                value = json.loads(data)
            except ValueError:
                self.log(line)
                return
            if prefix in ("NOXLAB_ITEM", "NOXLAB_ITEM_SAVED"):
                if isinstance(value, dict):
                    self.playlist_event(value, saved=prefix == "NOXLAB_ITEM_SAVED")
            elif prefix == "NOXLAB_PROGRESS":
                self.show_progress(value)
            elif prefix == "NOXLAB_FILE":
                self.clear_metrics()
                self.filename.set(Path(value).name)
                self.stage.set("Downloading")
                self.log("Downloading " + Path(value).name)
            else:
                self.transfer_paths.append(value)
            return
        self.log(line)
        if line.startswith("ERROR:"):
            self.filename.set(line.removeprefix("ERROR:").strip())
            if self.last_request and self.last_request.cookies_browser in BROWSER_NAMES:
                problem = line.lower()
                if "could not copy" in problem and "cookie" in problem:
                    self.log("Fully exit the selected internet browser, then retry under your usual Windows account.", "muted")
                elif "decrypt" in problem or "dpapi" in problem:
                    self.log("The engine could not read the saved login. Use your usual Windows account. If you switch browsers, update Cookies and start a new download.", "muted")
                elif "could not find" in problem and "cookies database" in problem:
                    self.log("No cookie database was found at the reported path. Check that the selected internet browser and profile match the one where you signed in.", "muted")
        elif line.startswith(("[Merger]", "[ExtractAudio]", "[Fixup")):
            self.stage.set("Processing")

    def _run_process(self, command: list[str], transfer=False) -> int:
        creationflags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        try:
            self.process = subprocess.Popen(
                command,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                creationflags=creationflags,
            )
            assert self.process.stdout is not None
            if self.cancelled and (
                transfer or command == downloader.update_engine_command()
            ):
                self._stop_process(self.process)
            for line in self.process.stdout:
                self.after(
                    0, self._transfer_line if transfer else self.log, line.rstrip()
                )
            return self.process.wait()
        except OSError as error:
            self.after(0, lambda message=str(error): self.log(message, "error"))
            return 1

    def _download_start_failed(self, message: str, browser="none") -> None:
        self.transferring = False
        self.flash_troubleshoot()
        self.stage.set("Failed")
        self.state_label.configure(fg=CORAL)
        self.filename.set(message)
        self.transfer_actions(self.retry_button)
        self.log(f"ERROR: {message}", "error")
        for hint in downloader.download_failure_help():
            self.log(hint, "error")
        self._finish_process_ui("Download failed.", False)
        if not self.cancelled:
            self.remind_about_browser(browser)

    def _start_process_ui(self, message: str, cancellable: bool = True) -> None:
        self.set_running(True, cancellable)
        self.status_var.set(message)
        self.log("")
        self.log(message, "muted")

    def _finish_process_ui(self, message: str, ok: bool) -> None:
        self.update_stop.pack_forget()
        self.log(message, "ok" if ok else "error")
        self.status_var.set(message)
        self.set_running(False)
        self.process = None


def main() -> int:
    set_windows_app_user_model_id()
    app = DownloaderApp()
    app.mainloop()
    return 0


def set_windows_app_user_model_id() -> None:
    if os.name != "nt":
        return
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_USER_MODEL_ID)
    except Exception:
        pass


if __name__ == "__main__":
    raise SystemExit(main())
