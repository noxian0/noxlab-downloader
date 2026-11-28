"""Tk presentation for the Windows downloader."""

import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk

import downloader

BG, HEADER, PANEL, INPUT = "#18191d", "#101114", "#202126", "#141519"
LINE, BTN, WHITE, SOFT, MUTED = "#393b43", "#303137", "#f4f3f1", "#c6c6ce", "#a4a4b0"
CORAL, MINT = "#ff655c", "#66d3c1"
FONT = "Segoe UI"
BRAND = r"""
 _  _  __  _  _ _     __  ___
| \| |/  \| \/ | |   /  \| _ )
| .  | () |>  <| |__| /\ | _ \
|_|\_|\__/|_/\_|____|_||_|___/
""".strip("\n")

# One ASCII stencil per letter. Solid cells stay crisp at small title sizes.
_GLYPHS = {
    "D": ("####.", "#...#", "#...#", "#...#", "#...#", "#...#", "####."),
    "O": (".###.", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."),
    "W": ("#...#", "#...#", "#...#", "#...#", "#.#.#", "#.#.#", ".#.#."),
    "N": ("#...#", "##..#", "##..#", "#.#.#", "#..##", "#..##", "#...#"),
    "L": ("#....", "#....", "#....", "#....", "#....", "#....", "#####"),
    "A": (".###.", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"),
    "E": ("#####", "#....", "#....", "####.", "#....", "#....", "#####"),
    "R": ("####.", "#...#", "#...#", "####.", "#.#..", "#..#.", "#...#"),
}


def downloader_wordmark(parent):
    rows = ["..".join(parts) for parts in zip(*(_GLYPHS[c] for c in "DOWNLOADER"))]
    tile = tk.PhotoImage(master=parent, width=len(rows[0]), height=len(rows))
    tile.put(" ".join("{" + " ".join(WHITE if c == "#" else HEADER for c in row) + "}" for row in rows))
    cell = max(2, round(parent.winfo_fpixels("2.25p")))
    image = tile.zoom(cell, cell)
    mark = tk.Label(parent, image=image, bg=HEADER, bd=0, padx=0, pady=0)
    mark.image = image
    return mark


def label(
    parent, text="", *, var=None, size=10, color=SOFT, bold=False, font=FONT, **opts
):
    return tk.Label(
        parent,
        text=text,
        textvariable=var,
        bg=parent["bg"],
        fg=color,
        font=(font, size, "bold" if bold else "normal"),
        bd=0,
        padx=0,
        pady=0,
        anchor="w",
        justify="left",
        **opts,
    )


def rule(parent):
    tk.Frame(parent, height=1, bg=LINE).pack(fill="x")


def row(parent, **opts):
    return tk.Frame(parent, bg=parent["bg"], **opts)


def button(parent, text, action, style="TButton"):
    return ttk.Button(parent, text=text, command=action, style=style, cursor="hand2")


def metric_size(value):
    if not isinstance(value, (float, int)):
        return "\u2014"
    for unit in ("B", "KB", "MB", "GB"):
        if value < 1024 or unit == "GB":
            return f"{value:.0f} {unit}" if unit == "B" else f"{value:.1f} {unit}"
        value /= 1024


class DesktopView:
    def _build_style(self):
        style = ttk.Style(self)
        style.theme_use("clam")
        self.option_add("*Font", "{Segoe UI} 10")
        self.option_add("*TCombobox*Listbox.background", INPUT)
        self.option_add("*TCombobox*Listbox.foreground", WHITE)
        self.option_add("*TCombobox*Listbox.selectBackground", BTN)
        self.option_add("*TCombobox*Listbox.selectForeground", WHITE)
        for name, fill, fg, hot in [
            ("TButton", BTN, WHITE, "#40424a"),
            ("Primary.TButton", CORAL, HEADER, "#ff877f"),
            ("Quiet.TButton", BG, SOFT, BTN),
            ("Header.TButton", HEADER, SOFT, BTN),
        ]:
            style.configure(
                name,
                background=fill,
                foreground=fg,
                borderwidth=0,
                relief="flat",
                padding=(13, 8),
                font=(FONT, 10, "bold" if name.startswith("Primary") else "normal"),
            )
            style.map(
                name,
                background=[("disabled", BTN), ("active", hot)],
                foreground=[("disabled", MUTED)],
            )
        style.configure(
            "TCombobox",
            fieldbackground=INPUT,
            background=BTN,
            foreground=WHITE,
            arrowcolor=SOFT,
            bordercolor=LINE,
            lightcolor=LINE,
            darkcolor=LINE,
            padding=5,
        )
        style.map(
            "TCombobox",
            fieldbackground=[("readonly", INPUT)],
            foreground=[("disabled", MUTED), ("readonly", WHITE)],
            selectbackground=[("readonly", INPUT)],
            selectforeground=[("readonly", WHITE)],
        )
        style.configure(
            "TCheckbutton", background=BG, foreground=WHITE, indicatorbackground=INPUT
        )
        style.map(
            "TCheckbutton",
            background=[("active", BG)],
            indicatorbackground=[("selected", MINT)],
        )
        style.configure(
            "Transfer.Horizontal.TProgressbar",
            background=MINT,
            troughcolor="#303238",
            lightcolor=MINT,
            darkcolor=MINT,
            borderwidth=0,
            thickness=7,
        )

    def _build_ui(self):
        self.configure(bg=BG)
        self.dialogs = {}
        self.url_var = tk.StringVar()
        self.mode_var = tk.StringVar(value="video")
        self.resolution_var = tk.StringVar(value="1080")
        self.format_var = tk.StringVar(value="mp4")
        self.cookies_var = tk.StringVar(value="none")
        self.proxy_var = tk.StringVar()
        self.playlist_var = tk.BooleanVar()
        self.status_var = tk.StringVar(value="Ready")
        self.node_status = tk.StringVar()
        self.flash_timer = None
        self.filename = tk.StringVar(value="Waiting for a link")
        self.stage = tk.StringVar(value="Idle")
        self.playlist_status = tk.StringVar()
        self.percent = tk.StringVar(value="\u2014")
        self.metrics = [tk.StringVar(value="\u2014") for _ in range(3)]
        self.transfer_paths = []
        self.last_request = None
        self.cancelled = False

        head = tk.Frame(self, bg=HEADER, padx=24, pady=9)
        head.pack(fill="x")
        label(head, BRAND, size=7, font="Consolas", bold=True, color=CORAL).pack(
            side="left"
        )
        tk.Frame(head, bg=LINE, width=1, height=27).pack(side="left", padx=16)
        downloader_wordmark(head).pack(side="left")
        self.help_button = button(head, "Troubleshoot", self.open_troubleshoot, "Header.TButton")
        self.help_button.pack(side="right")
        rule(self)
        foot = tk.Frame(self, bg=HEADER, padx=18, pady=2)
        foot.pack(side="bottom", fill="x")
        button(foot, "Downloads folder", self.open_downloads, "Header.TButton").pack(
            side="right"
        )
        button(foot, "Change folder", self.change_folder, "Header.TButton").pack(side="right")
        label(
            foot, "Discord: noxian_    /    GitHub: noxian0", size=9, color=MUTED
        ).pack(side="left")
        work = tk.Frame(self, bg=BG, padx=24, pady=16)
        work.pack(fill="both", expand=True)
        label(work, "Source link", size=14, bold=True, color=WHITE).pack(
            anchor="w", pady=(0, 7)
        )
        source = row(work)
        source.pack(fill="x")
        self.download_button = button(
            source, "\u2193   Download", self.start_download, "Primary.TButton"
        )
        self.download_button.pack(side="right", padx=(10, 0), fill="y")
        button(source, "Clear", self.clear_downloads, "Quiet.TButton").pack(side="right")
        field = tk.Frame(
            source,
            bg=INPUT,
            highlightbackground=LINE,
            highlightcolor=MINT,
            highlightthickness=1,
        )
        field.pack(side="left", fill="both", expand=True)
        label(field, "\ue71b", font="Segoe MDL2 Assets", size=12, color=MUTED).pack(
            side="left", padx=10
        )
        self.source_entry = tk.Entry(
            field,
            textvariable=self.url_var,
            bg=INPUT,
            fg=WHITE,
            insertbackground=WHITE,
            bd=0,
            highlightthickness=0,
            font=(FONT, 11),
            width=16,
        )
        self.source_entry.pack(side="left", fill="both", expand=True, pady=5)
        self.source_entry.bind("<Return>", lambda _: self.start_download())
        self.source_entry.bind(
            "<FocusIn>", lambda _: field.configure(highlightbackground=MINT)
        )
        self.source_entry.bind(
            "<FocusOut>", lambda _: field.configure(highlightbackground=LINE)
        )
        self.prompt = label(
            self.source_entry, "Paste a video or audio link", color=MUTED
        )
        self.prompt.bind("<Button-1>", lambda _: self.source_entry.focus_set())

        def sync_prompt(*_):
            if self.url_var.get():
                self.prompt.place_forget()
            else:
                self.prompt.place(x=1, rely=0.5, anchor="w")

        self.url_var.trace_add("write", sync_prompt)
        sync_prompt()
        button(field, "Paste", self.paste_source).pack(side="right", padx=3, pady=3)
        options = row(work)
        options.pack(fill="x", pady=(5, 6))
        for i, (name, var, values) in enumerate((
            ("Mode", self.mode_var, ("video", "audio", "mute")),
            ("Resolution", self.resolution_var, downloader.RESOLUTIONS),
            ("Format", self.format_var, downloader.VIDEO_FORMATS),
            ("Cookies", self.cookies_var, downloader.COOKIE_BROWSERS),
        )):
            options.columnconfigure(i, weight=1, uniform="selector")
            label(options, name, size=9).grid(row=0, column=i, sticky="w")
            box = ttk.Combobox(options, textvariable=var, values=values, state="readonly", width=6)
            box.grid(row=1, column=i, padx=(0, 6), sticky="ew")
            if i == 1:
                self.resolution_box = box
            elif i == 2:
                self.format_box = box
        button(options, "Proxy / playlist", lambda: self.show_dialog("Proxy and playlist"), "Quiet.TButton").grid(row=1, column=4)
        rule(work)
        section = row(work)
        section.pack(fill="x", pady=(12, 7))
        label(section, "Current download", bold=True, color=WHITE, size=14).pack(
            side="left"
        )
        self.queue_button = button(section, "", self.next_queued, "Quiet.TButton")
        button(
            section, "View output", lambda: self.show_dialog("Output"), "Quiet.TButton"
        ).pack(side="right")

        panel = tk.Frame(
            work,
            bg=PANEL,
            highlightthickness=1,
            highlightbackground=LINE,
            padx=18,
            pady=14,
        )
        panel.pack(fill="both", expand=True)
        self.state_label = label(panel, var=self.stage, color=MINT, size=10, bold=True)
        self.state_label.grid(row=0, column=0, sticky="w")
        label(panel, var=self.playlist_status, color=SOFT, size=10).grid(row=0, column=0, sticky="e")
        panel.columnconfigure(0, weight=1)
        panel.rowconfigure(1, weight=1)
        identity = row(panel)
        identity.grid(row=1, column=0, sticky="nsew", pady=4)
        self.file_glyph = label(
            identity, "\ue896", font="Segoe MDL2 Assets", size=21, color=MINT
        )
        self.file_glyph.pack(side="left", padx=(0, 14))
        self.name_label = label(identity, size=16, bold=True, color=WHITE, width=1)
        self.name_label.pack(side="left", expand=True, fill="x")
        title_font = tkfont.Font(font=self.name_label["font"])

        def fit_title(*_):
            width = max(1, self.name_label.winfo_width() - 2)
            rest = self.filename.get()
            lines = []
            for i in range(int(self.name_label["height"])):
                if title_font.measure(rest) <= width:
                    lines.append(rest)
                    break
                last = i + 1 == int(self.name_label["height"])
                suffix = "\u2026" if last else ""
                lo, hi = 0, len(rest)
                while lo < hi:
                    mid = (lo + hi + 1) // 2
                    if title_font.measure(rest[:mid] + suffix) <= width:
                        lo = mid
                    else:
                        hi = mid - 1
                split = lo if last else rest.rfind(" ", 0, lo + 1)
                split = split if split > 0 else lo
                lines.append(rest[:split].rstrip() + suffix)
                rest = rest[split:].lstrip()
            self.name_label.configure(text="\n".join(lines))

        self.name_label.configure(height=2)
        self.name_label.bind("<Configure>", fit_title)
        self.filename.trace_add("write", fit_title)
        self.retry_button = button(identity, "Retry", self.retry_download)
        self.folder_button = button(identity, "Open folder", lambda: self.open_downloads(self.last_request.output))
        self.stop_button = button(identity, "Stop", self.stop_download)
        progress_line = row(panel)
        progress_line.grid(row=2, column=0, sticky="ew")
        label(
            progress_line,
            var=self.percent,
            size=13,
            bold=True,
            font="Consolas",
            color=MINT,
            width=5,
        ).pack(side="right", padx=(12, 0))
        self.bar = ttk.Progressbar(
            progress_line, style="Transfer.Horizontal.TProgressbar", maximum=100
        )
        self.bar.pack(side="left", fill="x", expand=True)
        stats = row(panel)
        stats.grid(row=3, column=0, sticky="ew", pady=(6, 0))
        for i, (title, var) in enumerate(
            zip(("Downloaded", "Speed", "Time left"), self.metrics)
        ):
            stats.columnconfigure(i, weight=1, uniform="stat")
            col = row(stats)
            col.grid(row=0, column=i, sticky="ew")
            label(col, title, size=9, color=MUTED).pack(anchor="w")
            label(col, var=var, size=11, color=WHITE, font="Consolas").pack(anchor="w")
        self._build_dialogs()

        def compact(event):
            if event.widget is self:
                small = event.height < 520
                work.configure(pady=8 if small else 16)
                panel.configure(pady=7 if small else 14)
                self.name_label.configure(height=1 if small else 2)
                fit_title()

        self.bind("<Configure>", compact, add="+")

    def _dialog(self, title):
        dialog = tk.Toplevel(self)
        dialog.withdraw()
        dialog.title(title + " | NoxLab Downloader")
        dialog.configure(bg=BG)
        dialog.transient(self)
        dialog.protocol("WM_DELETE_WINDOW", dialog.withdraw)
        dialog.bind("<Escape>", lambda _: dialog.withdraw())
        self.dialogs[title] = dialog
        body = tk.Frame(dialog, bg=BG, padx=18, pady=14)
        body.pack(fill="both", expand=True)
        return body

    def show_dialog(self, title):
        dialog = self.dialogs[title]
        if not dialog.winfo_viewable():
            dialog.geometry(
                f"+{max(0, self.winfo_rootx() + 30)}+{max(0, self.winfo_rooty() + 40)}"
            )
        dialog.deiconify()
        self._apply_dark_title_bar(dialog)
        dialog.lift()
        dialog.focus_set()

    def clear_help_alert(self):
        if self.flash_timer is not None:
            self.after_cancel(self.flash_timer)
            self.flash_timer = None
        self.help_button.configure(style="Header.TButton")

    def flash_troubleshoot(self):
        self.clear_help_alert()
        def pulse(step=0):
            self.help_button.configure(style="Primary.TButton" if step % 2 == 0 else "Header.TButton")
            self.flash_timer = self.after(600, pulse, step + 1) if step < 4 else None
        pulse()

    def open_troubleshoot(self):
        self.clear_help_alert()
        self.show_dialog("Troubleshoot")

    def _build_dialogs(self):
        options = self._dialog("Proxy and playlist")
        label(options, "Proxy URL").grid(row=4, column=0, sticky="w")
        tk.Entry(
            options,
            textvariable=self.proxy_var,
            bg=INPUT,
            fg=WHITE,
            insertbackground=WHITE,
            relief="flat",
            highlightthickness=1,
            highlightbackground=LINE,
            highlightcolor=MINT,
        ).grid(row=4, column=1, sticky="ew", ipady=4, pady=5)
        label(
            options, "Optional, e.g. socks5://127.0.0.1:1080", size=9, color=MUTED
        ).grid(row=5, column=1, sticky="w")
        ttk.Checkbutton(
            options, text="Download playlist", variable=self.playlist_var
        ).grid(row=6, columnspan=2, sticky="w", pady=10)
        button(options, "Done", self.dialogs["Proxy and playlist"].withdraw).grid(
            row=7, column=1, sticky="e"
        )
        self.mode_var.trace_add("write", lambda *_: self._update_format_choices())
        tools = self._dialog("Troubleshoot")
        self.update_button = button(tools, "Update yt-dlp", self.update_engine)
        self.update_button.pack(anchor="w", pady=(0, 10))
        self.update_stop = button(tools, "Stop update", self.stop_download)
        rule(tools)
        self.node_button = button(tools, "Install Node.js LTS", self.install_node)
        self.node_button.pack(anchor="w", pady=(10, 5))
        label(tools, var=self.node_status, size=9, wraplength=330).pack(anchor="w")
        label(tools, var=self.status_var, wraplength=330, color=MINT).pack(
            anchor="w", pady=(12, 0)
        )
        button(tools, "View output", lambda: self.show_dialog("Output")).pack(
            anchor="w", pady=(8, 0)
        )
        button(tools, "Still not working? Check README", self.open_troubleshooting_guide).pack(
            anchor="w", pady=(8, 0)
        )
        self._refresh_node_status()
        out = self._dialog("Output")
        self.dialogs["Output"].geometry("640x350")
        actions = row(out)
        actions.pack(fill="x", pady=(0, 6))
        self.last_error = ""
        self.copy_error_button = button(actions, "Copy last error", self.copy_error)
        self.copy_error_button.configure(state="disabled")
        self.copy_error_button.pack(side="left")
        button(actions, "Clear output", self.clear_output).pack(side="right")
        self.output = tk.Text(
            out,
            bg=INPUT,
            fg=SOFT,
            bd=0,
            padx=10,
            pady=8,
            font=("Consolas", 9),
            wrap="word",
            state="disabled",
        )
        scrollbar = ttk.Scrollbar(out, command=self.output.yview)
        scrollbar.pack(side="right", fill="y")
        self.output.configure(yscrollcommand=scrollbar.set)
        self.output.pack(fill="both", expand=True)
        self.output.bind("<Control-c>", self.copy_selection)
        menu = tk.Menu(self.output, tearoff=False)
        menu.add_command(label="Copy selection", command=self.copy_selection)
        self.output.bind("<Button-3>", lambda e: menu.tk_popup(e.x_root, e.y_root))
        for tag, color in (("ok", MINT), ("error", CORAL), ("muted", MUTED)):
            self.output.tag_configure(tag, foreground=color)

    def copy_error(self):
        if self.last_error:
            self.clipboard_clear()
            self.clipboard_append(self.last_error)

    def copy_selection(self, event=None):
        if self.output.tag_ranges("sel"):
            selected = self.output.get("sel.first", "sel.last")
            self.clipboard_clear()
            self.clipboard_append(selected)
        return "break"

    def paste_source(self):
        try:
            self.url_var.set(self.clipboard_get().strip())
        except tk.TclError:
            pass
        self.source_entry.focus_set()

    def clear_metrics(self):
        self.bar.stop()
        self.bar.configure(mode="determinate", value=0)
        self.percent.set("\u2014")
        for var in self.metrics:
            var.set("\u2014")

    def show_progress(self, event):
        size, total, speed, eta = (
            event.get(k) for k in ("downloaded_bytes", "total_bytes", "speed", "eta")
        )
        if not isinstance(total, (int, float)):
            total = event.get("total_bytes_estimate")
        self.stage.set("Downloading")
        if (
            isinstance(total, (int, float))
            and total > 0
            and isinstance(size, (int, float))
        ):
            self.bar.stop()
            pct = min(size * 100 / total, 100)
            self.bar.configure(mode="determinate", value=pct)
            self.percent.set(f"{pct:.0f}%")
        elif str(self.bar["mode"]) != "indeterminate":
            self.bar.configure(mode="indeterminate")
            self.bar.start(40)
            self.percent.set("\u2014")
        self.metrics[0].set(metric_size(size))
        self.metrics[1].set(
            metric_size(speed) + "/s" if isinstance(speed, (int, float)) else "\u2014"
        )
        self.metrics[2].set(
            f"{int(eta) // 60}:{int(eta) % 60:02}"
            if isinstance(eta, (int, float))
            else "\u2014"
        )
        if event.get("status") == "finished":
            self.stage.set("Finishing")

    def transfer_actions(self, action=None):
        for btn in (self.stop_button, self.folder_button, self.retry_button):
            btn.pack_forget()
        if action is not None:
            action.pack(side="right", before=self.name_label, padx=(8, 0))
