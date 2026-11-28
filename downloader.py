from __future__ import annotations

import argparse
import copy
import os
import shutil
import subprocess
import sys
import unicodedata
from pathlib import Path
from urllib.parse import urlparse


APP_NAME = "Noxlab Downloader"
PROJECT_DIR = Path(__file__).resolve().parent
PORTABLE_FFMPEG_BIN = PROJECT_DIR / "tools" / "ffmpeg" / "bin"
VIDEO_FORMATS = ("mp4", "mkv", "webm")
AUDIO_FORMATS = ("mp3", "m4a", "wav", "flac", "opus")
RESOLUTIONS = ("best", "2160", "1440", "1080", "720", "480", "360", "240")
COOKIE_BROWSERS = ("none", "chrome", "edge", "firefox", "brave", "opera", "opera-gx", "vivaldi")
JS_RUNTIMES = ("auto", "none", "node", "deno")
ANSI = {
    "reset": "\033[0m",
    "dark_red": "\033[31m",
    "red": "\033[91m",
    "gray": "\033[37m",
    "dark_gray": "\033[90m",
    "green": "\033[92m",
}

NOXLAB_WORDMARK = (
    r" _   _  _____ __   __ _       ___   ______        ____                      _                 _           ",
    r"| \ | |/  _  \\ \ / /| |     / _ \  | ___ \      |  _ \  _____      ___ __ | | ___   __ _  __| | ___ _ __ ",
    r"|  \| || | | | \ V / | |    / /_\ \ | |_/ /      | | | |/ _ \ \ /\ / / '_ \| |/ _ \ / _` |/ _` |/ _ \ '__|",
    r"| . ` || | | | /   \ | |    |  _  | | ___ \      | |_| | (_) \ V  V /| | | | | (_) | (_| | (_| |  __/ |   ",
    r"| |\  |\ \_/ // /^\ \| |____| | | | | |_/ /      |____/ \___/ \_/\_/ |_| |_|_|\___/ \__,_|\__,_|\___|_|   ",
    r"\_| \_/ \___/ \/   \/\_____/\_| |_/ \____/                                                                ",
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="noxdl",
        description="Download videos or audio by link from sites supported by yt-dlp.",
    )
    parser.add_argument("url", nargs="?", help="Video, reel, short, post, or playlist URL.")
    parser.add_argument(
        "-r",
        "--resolution",
        choices=RESOLUTIONS,
        default=None,
        help="Maximum video height. Use 'best' for the best available quality.",
    )
    parser.add_argument(
        "-m",
        "--mode",
        choices=("video", "audio", "mute"),
        default=None,
        help="Download video with sound, audio only, or video without sound.",
    )
    parser.add_argument(
        "-f",
        "--format",
        default=None,
        help="Output format. Video: mp4, mkv, webm. Audio: mp3, m4a, wav, flac, opus.",
    )
    parser.add_argument(
        "-o",
        "--output",
        default="downloads",
        help="Output folder. Default: downloads",
    )
    parser.add_argument(
        "--cookies-browser",
        choices=COOKIE_BROWSERS,
        default="none",
        help="Use browser cookies for sites that require login, such as some Instagram links.",
    )
    parser.add_argument(
        "--proxy",
        default=None,
        help="Proxy URL for region-blocked links, e.g. http://127.0.0.1:8080 or socks5://127.0.0.1:1080.",
    )
    parser.add_argument(
        "--js-runtime",
        choices=JS_RUNTIMES,
        default="auto",
        help="JavaScript runtime for yt-dlp extraction. Default: auto-detect Node or Deno.",
    )
    parser.add_argument(
        "--remote-components",
        default="ejs:github",
        help="Remote yt-dlp helper components to allow. Default: ejs:github.",
    )
    parser.add_argument(
        "--no-remote-components",
        action="store_true",
        help="Do not allow yt-dlp to fetch remote helper components.",
    )
    parser.add_argument(
        "--list-formats",
        action="store_true",
        help="Show all formats yt-dlp sees for the URL, then exit.",
    )
    parser.add_argument(
        "--playlist",
        action="store_true",
        help="Allow playlist downloads. By default only the single given item is downloaded.",
    )
    parser.add_argument(
        "--update-engine",
        action="store_true",
        help="Upgrade yt-dlp before running.",
    )
    return parser


def detect_js_runtime(choice: str) -> str | None:
    if choice == "none":
        return None

    candidates = ("node", "deno") if choice == "auto" else (choice,)
    for runtime in candidates:
        path = shutil.which(runtime)
        if path:
            return f"{runtime}:{path}"
        if runtime == "node" and os.name == "nt":
            # The GUI keeps its old PATH when the Node installer changes Windows PATH.
            import winreg

            for hive, key in ((winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Node.js"),
                              (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Node.js")):
                try:
                    with winreg.OpenKey(hive, key) as registry_key:
                        folder, _ = winreg.QueryValueEx(registry_key, "InstallPath")
                    executable = Path(folder) / "node.exe"
                    if executable.is_file():
                        return f"node:{executable}"
                except OSError:
                    pass
            for variable in ("ProgramW6432", "ProgramFiles", "ProgramFiles(x86)"):
                folder = os.environ.get(variable)
                if folder:
                    executable = Path(folder) / "nodejs" / "node.exe"
                    if executable.is_file():
                        return f"node:{executable}"
    return None


def node_install_command() -> list[str]:
    return [
        "powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
        str(PROJECT_DIR / "install-runtime.ps1"), "-Runtime", "Node",
    ]


def download_failure_help() -> tuple[str, ...]:
    return (
        "Try Update Engine, then retry the download.",
        "Node.js LTS is recommended for YouTube. Use Install Node.js LTS in the app if YouTube downloads fail.",
        "If it still fails with Access denied or a file-permission error, close the app, right-click its shortcut and choose Run as administrator.",
        "Administrator mode will not fix unavailable videos, site restrictions, or missing browser cookies.",
        "For login-only links, select browser cookies; for region blocks, check your system-wide VPN/proxy.",
    )


def detect_ffmpeg() -> str | None:
    """Return an FFmpeg folder only when it also contains ffprobe."""
    portable_ffmpeg = PORTABLE_FFMPEG_BIN / "ffmpeg.exe"
    portable_ffprobe = PORTABLE_FFMPEG_BIN / "ffprobe.exe"
    if portable_ffmpeg.is_file() and portable_ffprobe.is_file():
        return str(PORTABLE_FFMPEG_BIN)

    ffmpeg_path = shutil.which("ffmpeg")
    ffprobe_path = shutil.which("ffprobe")
    if not ffmpeg_path or not ffprobe_path:
        return None

    ffmpeg_dir = Path(ffmpeg_path).resolve().parent
    ffprobe_dir = Path(ffprobe_path).resolve().parent
    if ffmpeg_dir == ffprobe_dir:
        return str(ffmpeg_dir)
    return None


def full_ffmpeg_available() -> bool:
    return detect_ffmpeg() is not None


def ffmpeg_setup_message() -> str:
    return "Full FFmpeg (ffmpeg.exe and ffprobe.exe) is missing. Run setup.bat, then try again."


def browser_cookie_source(browser: str) -> str:
    if browser == "opera-gx":
        opera_gx_profile = Path(os.environ.get("APPDATA", "")) / "Opera Software" / "Opera GX Stable"
        # yt-dlp treats a bare Opera profile name as regular Opera, not GX.
        return f"opera:{opera_gx_profile.resolve()}"
    return browser


def yt_dlp_command() -> list[str]:
    python_exe = Path(sys.executable)
    if python_exe.name.lower() == "pythonw.exe":
        console_python = python_exe.with_name("python.exe")
        if console_python.exists():
            python_exe = console_python
    return [str(python_exe), "-m", "yt_dlp"]


def ensure_engine() -> None:
    result = subprocess.run(
        yt_dlp_command() + ["--version"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        text=True,
    )
    if result.returncode != 0:
        print("yt-dlp is not installed yet.")
        print("Run setup.bat first, or run: python -m pip install -r requirements.txt")
        raise SystemExit(1)


def update_engine() -> None:
    print("Updating yt-dlp...")
    subprocess.run(
        update_engine_command(),
        check=True,
    )


def update_engine_command() -> list[str]:
    """Install yt-dlp with its supported browser-impersonation backend."""
    return [
        yt_dlp_command()[0],
        "-m",
        "pip",
        "install",
        "--upgrade",
        "yt-dlp[default,curl-cffi]",
    ]


def color_text(text: str, color: str) -> str:
    if not sys.stdout.isatty():
        return text
    return f"{ANSI[color]}{text}{ANSI['reset']}"


def enable_windows_virtual_terminal() -> None:
    if os.name != "nt" or not sys.stdout.isatty():
        return

    try:
        import ctypes
    except ImportError:
        return

    kernel32 = ctypes.windll.kernel32
    handle = kernel32.GetStdHandle(-11)
    mode = ctypes.c_uint32()
    if not kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
        return
    kernel32.SetConsoleMode(handle, mode.value | 0x0004)


def configure_text_output() -> None:
    """Keep a non-UTF-8 Windows console from crashing on media titles."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="backslashreplace")
        except (AttributeError, OSError):
            pass


def configure_interactive_console() -> None:
    if os.name != "nt" or not sys.stdout.isatty():
        return

    enable_windows_virtual_terminal()
    try:
        subprocess.run(
            ["cmd", "/c", "mode con: cols=132 lines=42"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
    except OSError:
        pass


def clear_screen() -> None:
    if sys.stdout.isatty():
        print("\033[3J\033[2J\033[H", end="", flush=True)


def write_banner() -> None:
    clear_screen()
    rule = "  " + "=" * 116
    print()
    print(color_text(rule, "dark_red"))
    for line in NOXLAB_WORDMARK:
        print(color_text("  " + line, "red"))
    print(color_text(rule, "dark_red"))
    print(color_text("  [ NoxLab ]  Discord: noxian_  |  GitHub: noxian0", "gray"))
    print(color_text("  Paste a link to download from YouTube, Instagram, TikTok, X/Twitter, and more.", "gray"))
    if not detect_js_runtime("auto"):
        print(color_text("  Node.js was not found. Some YouTube videos may fail until Node.js LTS is installed.", "dark_gray"))
    print()


def read_input(prompt: str) -> str:
    try:
        return sanitize_text(input(prompt))
    except EOFError:
        return ""


def sanitize_text(text: str) -> str:
    text = text.replace("\ufeff", "").replace("\xef\xbb\xbf", "")
    return "".join(char for char in text if unicodedata.category(char) != "Cf")


def choose(prompt: str, choices: tuple[str, ...], default: str) -> str:
    while True:
        print()
        for index, choice in enumerate(choices, start=1):
            suffix = " (default)" if choice == default else ""
            print(f"{index}. {choice}{suffix}")

        answer = read_input(f"{prompt}: ").strip().lower()
        if not answer:
            return default
        if answer in choices:
            return answer
        if answer.isdigit():
            selected = int(answer)
            if 1 <= selected <= len(choices):
                return choices[selected - 1]
        print("Please pick one of the listed options.")


def ask_yes_no(prompt: str, default: bool) -> bool:
    label = "Y/n" if default else "y/N"
    while True:
        answer = read_input(f"{prompt} [{label}]: ").strip().lower()
        if not answer:
            return default
        if answer in {"y", "yes"}:
            return True
        if answer in {"n", "no"}:
            return False
        print("Please answer yes or no.")


def interactive_args(args: argparse.Namespace, allow_empty_exit: bool = False) -> argparse.Namespace | None:
    write_banner()

    if not args.url:
        prompt = "Paste the video/reel/post link"
        if allow_empty_exit:
            prompt += " (or press Enter to exit)"
        args.url = read_input(prompt + ": ").strip()
    if not args.url:
        if allow_empty_exit:
            return None
        print("No URL entered.")
        raise SystemExit(1)

    if args.mode is None:
        args.mode = choose(
            "What do you want to download",
            ("video", "audio", "mute"),
            "video",
        )

    if args.mode == "audio":
        if args.format is None:
            args.format = choose("Audio format", AUDIO_FORMATS, "mp3")
        args.resolution = "best"
    else:
        if args.resolution is None:
            args.resolution = choose("Maximum resolution", RESOLUTIONS, "1080")
        if args.format is None:
            args.format = choose("Video format", VIDEO_FORMATS, "mp4")

    if args.cookies_browser == "none":
        use_cookies = ask_yes_no("Use browser cookies for login-only/private links", False)
        if use_cookies:
            args.cookies_browser = choose("Browser", COOKIE_BROWSERS[1:], "edge")

    if args.proxy is None:
        proxy = read_input("Proxy URL for country/region blocks (optional, press Enter to skip): ").strip()
        args.proxy = proxy or None

    args.playlist = ask_yes_no("Download full playlist if the link is a playlist", args.playlist)
    return args


def interactive_session(base_args: argparse.Namespace) -> int:
    configure_interactive_console()
    last_result = 0

    while True:
        current_args = copy.copy(base_args)
        current_args.url = None

        current_args = interactive_args(current_args, allow_empty_exit=True)
        if current_args is None:
            return last_result

        validate_args(current_args)
        last_result = run_download(current_args, wait_for_enter=True)


def validate_args(args: argparse.Namespace) -> None:
    if args.url:
        args.url = sanitize_text(args.url).strip()

    if not args.url:
        print("Missing URL.")
        raise SystemExit(2)

    if args.mode is None:
        args.mode = "video"
    if args.resolution is None:
        args.resolution = "best" if args.mode == "audio" else "1080"
    if args.format is None:
        args.format = "mp3" if args.mode == "audio" else "mp4"

    valid_formats = AUDIO_FORMATS if args.mode == "audio" else VIDEO_FORMATS
    if args.format not in valid_formats:
        allowed = ", ".join(valid_formats)
        print(f"Invalid format '{args.format}' for {args.mode} mode. Allowed: {allowed}")
        raise SystemExit(2)


def video_selector(resolution: str, muted: bool, output_format: str) -> str:
    ext_filter = f"[ext={output_format}]" if output_format in {"mp4", "webm"} else ""

    if resolution == "best":
        height_filter = ""
    else:
        height_filter = f"[height<={resolution}]"

    if muted:
        return (
            f"bestvideo{height_filter}{ext_filter}/"
            f"bestvideo{height_filter}/"
            f"best{height_filter}"
        )

    if output_format == "mp4":
        return (
            f"bestvideo{height_filter}[ext=mp4]+bestaudio[ext=m4a]/"
            f"bestvideo{height_filter}[ext=mp4]+bestaudio[acodec^=mp4a]/"
            f"bestvideo{height_filter}+bestaudio[ext=m4a]/"
            f"best{height_filter}[ext=mp4]/"
            "best[ext=mp4]/"
            f"bestvideo{height_filter}+bestaudio/"
            f"best{height_filter}/best"
        )

    return (
        f"bestvideo{height_filter}{ext_filter}+bestaudio/"
        f"bestvideo{height_filter}+bestaudio/"
        f"best{height_filter}/best"
    )


def is_tiktok_url(url: str) -> bool:
    hostname = urlparse(url).hostname or ""
    return hostname.lower() == "tiktok.com" or hostname.lower().endswith(".tiktok.com")


def tiktok_audio_source() -> str:
    """Avoid TikTok ByteVC variants that can be labelled AAC but contain no audio."""
    return (
        "best[ext=mp4][vcodec^=h264][acodec!=none]/"
        "best[ext=mp4][vcodec^=avc][acodec!=none]/"
        "download"
    )


def build_download_command(args: argparse.Namespace) -> list[str]:
    output_dir = Path(args.output)
    output_dir.mkdir(parents=True, exist_ok=True)
    output_template = str(output_dir / "%(title).180B [NOXLAB-DOWNLOADER].%(ext)s")

    command = yt_dlp_command()

    ffmpeg_path = detect_ffmpeg()
    if ffmpeg_path:
        command += ["--ffmpeg-location", ffmpeg_path]

    js_runtime = detect_js_runtime(args.js_runtime)
    if js_runtime:
        command += ["--js-runtimes", js_runtime]
        if not args.no_remote_components and args.remote_components:
            command += ["--remote-components", args.remote_components]

    if args.cookies_browser != "none":
        command += ["--cookies-from-browser", browser_cookie_source(args.cookies_browser)]

    if args.proxy:
        command += ["--proxy", args.proxy]

    if args.list_formats:
        return command + ["--list-formats", args.url]

    if not args.playlist:
        command.append("--no-playlist")

    command += [
        "--progress",
        "--newline",
        "--windows-filenames",
        "-o",
        output_template,
    ]

    if args.mode == "audio":
        audio_source = tiktok_audio_source() if is_tiktok_url(args.url) else "bestaudio/best"
        command += [
            "--extract-audio",
            "--audio-format",
            args.format,
            "--audio-quality",
            "0",
            "-f",
            audio_source,
        ]
    else:
        muted = args.mode == "mute"
        selector = (
            tiktok_audio_source()
            if not muted and args.format == "mp4" and is_tiktok_url(args.url)
            else video_selector(args.resolution, muted, args.format)
        )
        command += [
            "-f",
            selector,
            "--merge-output-format",
            args.format,
        ]
        if not muted and args.format == "mp4":
            # Preserve the video stream while making fallback audio Windows-friendly.
            command += ["--postprocessor-args", "Merger+ffmpeg_o:-c:a aac"]

    command.append(args.url)
    return command


def run_command(command: list[str]) -> int:
    print("\nRunning:")
    print(" ".join(f'"{part}"' if " " in part else part for part in command))
    print(flush=True)

    completed = subprocess.run(command)
    return completed.returncode


def snapshot_output_files(output_dir: Path) -> dict[Path, tuple[int, int]]:
    if not output_dir.exists():
        return {}
    return {
        path.resolve(): (path.stat().st_mtime_ns, path.stat().st_size)
        for path in output_dir.glob("*")
        if path.is_file()
    }


def changed_output_files(output_dir: Path, before: dict[Path, tuple[int, int]]) -> list[Path]:
    if not output_dir.exists():
        return []

    changed = []
    for path in output_dir.glob("*"):
        if not path.is_file():
            continue
        resolved = path.resolve()
        current_state = (path.stat().st_mtime_ns, path.stat().st_size)
        if before.get(resolved) != current_state:
            changed.append(resolved)
    return sorted(changed, key=lambda path: path.stat().st_mtime_ns, reverse=True)


def print_download_summary(result: int, output_dir: Path, files: list[Path]) -> None:
    print()
    if result == 0:
        print(color_text("Done.", "green"))
    else:
        print(color_text(f"Download failed. Exit code: {result}", "red"))
        print("Try updating the engine with: noxdl.bat --update-engine")
        for message in download_failure_help()[1:4]:
            print(message)
        print("For restricted/login-only links, retry with browser cookies enabled.")
        print("For country/region blocks, use a system-wide VPN or a proxy with --proxy.")
        print("If one resolution or format fails, try a lower resolution or MKV/WebM.")

    if files:
        print("Saved to:")
        for path in files:
            print(f"  {path}")
    else:
        print(f"Output folder: {output_dir.resolve()}")


def run_download(args: argparse.Namespace, wait_for_enter: bool = False) -> int:
    if not args.list_formats and not full_ffmpeg_available():
        print(color_text(ffmpeg_setup_message(), "red"))
        return 1

    output_dir = Path(args.output)
    before = snapshot_output_files(output_dir) if not args.list_formats else {}
    command = build_download_command(args)
    result = run_command(command)

    if not args.list_formats:
        files = changed_output_files(output_dir, before)
        print_download_summary(result, output_dir, files)
        if wait_for_enter:
            read_input("\nPress Enter to download another one...")

    return result


def main() -> int:
    configure_text_output()
    parser = build_parser()
    args = parser.parse_args()

    if args.update_engine:
        update_engine()
        if args.url is None and not args.list_formats:
            return 0

    ensure_engine()

    if args.url is None and not args.list_formats:
        return interactive_session(args)

    needs_menu = (
        args.url is None
        or args.mode is None
        or (args.mode != "audio" and args.resolution is None)
        or args.format is None
    )
    if needs_menu and not args.list_formats:
        configure_interactive_console()
        args = interactive_args(args)
        if args is None:
            return 0

    validate_args(args)
    return run_download(args)


if __name__ == "__main__":
    raise SystemExit(main())
