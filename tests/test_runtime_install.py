import runpy
import unittest
from pathlib import Path
from unittest.mock import patch

import downloader


App = runpy.run_path(str(Path(__file__).resolve().parents[1] / "NOXLAB_DOWNLOADER.pyw"))["DownloaderApp"]


class RuntimeInstallTests(unittest.TestCase):
    def setUp(self):
        self.icons = patch.multiple(App, _apply_window_icon=lambda _: None, _apply_dark_title_bar=lambda _: None)
        self.icons.start()
        self.app = App()
        self.app.withdraw()

    def tearDown(self):
        for callback in self.app.tk.call("after", "info"):
            self.app.after_cancel(callback)
        self.app.destroy()
        self.icons.stop()

    def finish_node(self, result, runtime):
        self.app._start_process_ui("Installing", cancellable=False)
        self.assertTrue(self.app.node_button.instate(["disabled"]))
        self.assertTrue(self.app.stop_button.instate(["disabled"]))
        with patch.object(self.app, "_run_process", return_value=result), patch.object(downloader, "detect_js_runtime", return_value=runtime):
            self.app._run_install_node()
            self.app.update()
        self.assertFalse(self.app.busy)
        self.assertFalse(self.app.node_button.instate(["disabled"]))

    def test_install_success(self):
        self.finish_node(0, "node:C:/Program Files/nodejs/node.exe")
        self.assertIn("Node.js is ready", self.app.status_var.get())

    def test_cancel_does_not_claim_success_when_old_node_exists(self):
        self.finish_node(1, "node:C:/Program Files/nodejs/node.exe")
        self.assertIn("did not finish", self.app.status_var.get())

    def test_completed_installer_requires_detectable_runtime(self):
        self.finish_node(0, None)
        self.assertIn("not detected", self.app.status_var.get())

    def test_repeated_click_cannot_launch_two_installers(self):
        with patch("threading.Thread") as thread:
            self.app.install_node()
            self.app.install_node()
            self.app.start_download()
            self.app.update_engine()
            self.assertEqual(thread.call_count, 1)

    def test_missing_powershell_recovers_controls(self):
        self.app._start_process_ui("Installing", cancellable=False)
        with patch("subprocess.Popen", side_effect=FileNotFoundError("powershell missing")):
            self.app._run_install_node()
            self.app.update()
        self.assertFalse(self.app.busy)
        self.assertIn("powershell missing", self.app.output.get("1.0", "end"))

    def test_permission_error_shows_node_and_admin_advice(self):
        self.app._start_process_ui("Downloading")
        with patch.object(downloader, "build_download_command", side_effect=PermissionError("Access denied")):
            self.app._run_download(downloader.build_parser().parse_args([]))
            self.app.update()
        self.assertFalse(self.app.busy)
        text = self.app.output.get("1.0", "end")
        self.assertIn("Install Node.js LTS", text)
        self.assertIn("Run as administrator", text)

    def test_node_can_be_found_without_refreshed_path(self):
        with patch("shutil.which", return_value=None):
            runtime = downloader.detect_js_runtime("node")
        # This machine already has Node installed; this verifies the registry/standard-folder fallback.
        if not runtime:
            self.skipTest("Node.js is not installed on this machine")
        self.assertTrue(Path(runtime.split(":", 1)[1]).is_file())

    def test_clear_waiting_links_does_not_touch_active_transfer(self):
        app = self.app
        with patch("threading.Thread"), patch.object(downloader, "full_ffmpeg_available", return_value=True):
            for link in ("one", "two", "three"):
                app.url_var.set(link)
                app.start_download()
            self.assertEqual([item.url for item in app.pending], ["two", "three"])
            app.url_var.set("unfinished input")
            app.clear_downloads()
            self.assertFalse(app.pending)
            self.assertEqual(app.url_var.get(), "")
            self.assertEqual(app.last_request.url, "one")
            self.assertTrue(app.transferring)
            self.assertFalse(app.cancelled)

    def test_playlist_counts_saved_items_not_indices_or_streams(self):
        app = self.app
        app._transfer_line('NOXLAB_ITEM {"playlist_index": 2}')
        self.assertEqual(app.playlist_status.get(), "Playlist: 0 of ? saved")
        item = '{"playlist_index": 2, "n_entries": 5}'
        for prefix in ("NOXLAB_ITEM", "NOXLAB_ITEM_SAVED", "NOXLAB_ITEM_SAVED"):
            app._transfer_line(f"{prefix} {item}")
        self.assertEqual(app.playlist_status.get(), "Playlist: 1 of 5 saved")
        app.clear_downloads()
        self.assertEqual(app.playlist_status.get(), "")

    def test_copy_error_copies_engine_message_not_followup_hint(self):
        app = self.app
        message = "ERROR: Could not copy Chrome cookie database. See https://github.com/yt-dlp/yt-dlp/issues/7271"
        app.cookies_var.set("opera-gx")
        app.last_request = app.current_args()
        app._transfer_line(message)
        self.assertIn("Fully exit the selected internet browser", app.output.get("1.0", "end"))
        with patch.object(app, "clipboard_clear"), patch.object(app, "clipboard_append") as put:
            app.copy_error_button.invoke()
            put.assert_called_once_with(message)
        app.clear_output()
        self.assertTrue(app.copy_error_button.instate(["disabled"]))

    def test_failed_transfer_reminds_only_for_its_selected_browser(self):
        app = self.app
        args = app.current_args()
        app.cookies_var.set("none")  # The form can change after queuing the request.
        with patch.object(downloader, "build_download_command", return_value=["yt-dlp", "url"]), \
             patch.object(app, "_run_process") as run, patch("tkinter.messagebox.showwarning") as popup:
            for browser in downloader.COOKIE_BROWSERS:
                with self.subTest(browser=browser):
                    popup.reset_mock()
                    args.cookies_browser = browser
                    run.return_value = 1
                    app._run_download(args)
                    app.update()
                    if browser == "none":
                        popup.assert_not_called()
                    else:
                        popup.assert_called_once()
                        self.assertIn(browser.replace("-", " "), popup.call_args.args[1].lower())
                        self.assertIn("Task Manager", popup.call_args.args[1])
            popup.reset_mock()
            args.cookies_browser = "chrome"
            for code, app.cancelled in [(0, False), (1, True)]:
                run.return_value = code
                app._run_download(args)
                app.update()
            popup.assert_not_called()

    def test_troubleshoot_guide_targets_existing_readme_section(self):
        with patch("webbrowser.open", return_value=True) as browser:
            self.app.open_troubleshooting_guide()
            browser.assert_called_once_with(
                "https://github.com/noxian0/noxlab-downloader/blob/main/README.md#if-a-download-fails"
            )

    def test_controls_fit_minimum_and_default_window_sizes(self):
        self.app.deiconify()
        self.app.transfer_actions(self.app.stop_button)
        for size in ("595x460", "900x580"):
            self.app.geometry(size)
            self.app.update()
            self.app.update_idletasks()
            for widget in (self.app.download_button, self.app.bar, self.app.stop_button):
                x = widget.winfo_rootx() - self.app.winfo_rootx()
                self.assertGreaterEqual(x, 0)
                self.assertLessEqual(x + widget.winfo_width(), self.app.winfo_width())
                self.assertGreaterEqual(widget.winfo_width(), widget.winfo_reqwidth())
                self.assertLessEqual(widget.winfo_rooty() + widget.winfo_height(),
                                     self.app.winfo_rooty() + self.app.winfo_height())


if __name__ == "__main__":
    unittest.main()
