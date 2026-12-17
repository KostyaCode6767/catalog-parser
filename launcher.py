import atexit
import math
import os
import queue
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path
import tkinter as tk
from tkinter import messagebox

from PIL import Image, ImageDraw, ImageFilter, ImageTk

IS_FROZEN = getattr(sys, "frozen", False)
BASE_DIR = Path(sys.executable).resolve().parent if IS_FROZEN else Path(__file__).resolve().parent
VENV_PYTHON = BASE_DIR / ".venv" / "Scripts" / "python.exe"
APP_PATH = BASE_DIR / "app.py"
LOGO_PATH = BASE_DIR / "assets" / "logo.png"
ICON_PATH = BASE_DIR / "assets" / "app_icon.ico"
PROFILE_DIR = BASE_DIR / "data" / ".app_profile"

HOST = "127.0.0.1"
PORT = 8501
MUTEX_PORT = 18501
APP_URL = f"http://{HOST}:{PORT}"
HEALTH_URL = f"{APP_URL}/_stcore/health"

SPLASH_W = 520
SPLASH_H = 320
MIN_SPLASH_SECONDS = 2.2
BG_TOP = (15, 23, 42)
BG_BOTTOM = (30, 41, 59)
ACCENT = (249, 115, 22)
CREATE_NO_WINDOW = 0x08000000


def _configure_dpi() -> None:
    if os.name == "nt":
        try:
            import ctypes

            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except (AttributeError, OSError):
            pass


def is_server_healthy() -> bool:
    try:
        with urllib.request.urlopen(HEALTH_URL, timeout=1.0) as response:
            return response.status == 200
    except OSError:
        return False


def find_browser() -> str | None:
    env_paths = [
        os.environ.get("PROGRAMFILES(X86)", ""),
        os.environ.get("PROGRAMFILES", ""),
        os.environ.get("LOCALAPPDATA", ""),
    ]
    candidates = [
        shutil.which("msedge"),
        shutil.which("chrome"),
    ]
    for base in env_paths:
        if not base:
            continue
        candidates.extend(
            [
                os.path.join(base, "Microsoft", "Edge", "Application", "msedge.exe"),
                os.path.join(base, "Google", "Chrome", "Application", "chrome.exe"),
            ]
        )
    for path in candidates:
        if path and os.path.isfile(path):
            return path
    return None


def acquire_single_instance_lock() -> socket.socket | None:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        sock.bind((HOST, MUTEX_PORT))
        sock.listen(1)
        return sock
    except OSError:
        sock.close()
        return None


def _prepare_browser_profile() -> None:
    import json

    default_dir = PROFILE_DIR / "Default"
    default_dir.mkdir(parents=True, exist_ok=True)
    prefs_path = default_dir / "Preferences"

    prefs: dict = {}
    if prefs_path.exists():
        try:
            prefs = json.loads(prefs_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            prefs = {}

    prefs.setdefault("translate", {})["enabled"] = False
    prefs.setdefault("browser", {})["check_default"] = False
    prefs.setdefault("profile", {})["exit_type"] = "Normal"
    prefs_path.write_text(json.dumps(prefs, ensure_ascii=False), encoding="utf-8")


def open_app_window(browser_path: str | None) -> subprocess.Popen | None:
    if not browser_path:
        webbrowser.open(APP_URL)
        return None

    _prepare_browser_profile()
    creationflags = CREATE_NO_WINDOW if os.name == "nt" else 0
    return subprocess.Popen(
        [
            browser_path,
            f"--user-data-dir={PROFILE_DIR}",
            "--no-first-run",
            "--no-default-browser-check",
            "--disable-features=Translate,EdgeTranslate,TranslateUI",
            "--disable-translate",
            "--lang=ru",
            f"--app={APP_URL}",
            "--window-size=1280,860",
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=creationflags,
    )


def _lerp(a: int, b: int, t: float) -> int:
    return int(a + (b - a) * t)


def build_splash_background(width: int, height: int, scale: int = 2) -> Image.Image:
    w, h = width * scale, height * scale
    img = Image.new("RGBA", (w, h))
    px = img.load()
    for y in range(h):
        for x in range(w):
            t = (x / w * 0.35 + y / h * 0.65)
            px[x, y] = (
                _lerp(BG_TOP[0], BG_BOTTOM[0], t),
                _lerp(BG_TOP[1], BG_BOTTOM[1], t),
                _lerp(BG_TOP[2], BG_BOTTOM[2], t),
                255,
            )

    glow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse((w * 0.55, -h * 0.45, w * 1.25, h * 0.55), fill=(*ACCENT, 46))
    gd.ellipse((-w * 0.35, h * 0.65, w * 0.35, h * 1.45), fill=(96, 165, 250, 28))
    glow = glow.filter(ImageFilter.GaussianBlur(w * 0.08))
    img = Image.alpha_composite(img, glow)

    mask = Image.new("L", (w, h), 0)
    md = ImageDraw.Draw(mask)
    radius = int(18 * scale)
    md.rounded_rectangle((0, 0, w - 1, h - 1), radius=radius, fill=255)
    img.putalpha(mask)

    border = ImageDraw.Draw(img)
    border.rounded_rectangle(
        (0, 0, w - 1, h - 1),
        radius=radius,
        outline=(71, 85, 105, 180),
        width=max(1, scale),
    )
    return img.resize((width, height), Image.Resampling.LANCZOS)


class SplashLauncher:
    def __init__(self) -> None:
        _configure_dpi()
        self.root = tk.Tk()
        self.root.withdraw()
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)
        self.root.attributes("-alpha", 0.0)
        if ICON_PATH.exists():
            try:
                self.root.iconbitmap(default=str(ICON_PATH))
            except tk.TclError:
                pass

        self.events: queue.Queue = queue.Queue()
        self.cancelled = False
        self.started_server = False
        self.server_proc: subprocess.Popen | None = None
        self.browser_proc: subprocess.Popen | None = None
        self.progress = 0.0
        self.target_progress = 8.0
        self.status_text = "Проверка окружения"
        self.dot_phase = 0
        self.start_time = time.monotonic()

        self._build_ui()
        self._center_window()
        self._bind_events()

        atexit.register(self._terminate_server)
        if os.name == "nt":
            signal.signal(signal.SIGTERM, lambda *_: self._on_signal())
            signal.signal(signal.SIGINT, lambda *_: self._on_signal())

    def _build_ui(self) -> None:
        bg_image = build_splash_background(SPLASH_W, SPLASH_H)
        self._bg_photo = ImageTk.PhotoImage(bg_image)

        self.canvas = tk.Canvas(
            self.root,
            width=SPLASH_W,
            height=SPLASH_H,
            highlightthickness=0,
            bd=0,
            bg="#0F172A",
        )
        self.canvas.pack(fill=tk.BOTH, expand=True)
        self.canvas.create_image(0, 0, image=self._bg_photo, anchor=tk.NW)

        if LOGO_PATH.exists():
            logo_img = Image.open(LOGO_PATH).convert("RGBA").resize((84, 84), Image.Resampling.LANCZOS)
            self._logo_photo = ImageTk.PhotoImage(logo_img)
            self.canvas.create_image(44, 48, image=self._logo_photo, anchor=tk.NW)
        else:
            self._logo_photo = None

        self.canvas.create_text(
            146,
            66,
            text="Мониторинг каталога и цен",
            anchor=tk.W,
            fill="#F8FAFC",
            font=("Segoe UI Semibold", 16),
        )
        self.canvas.create_text(
            146,
            98,
            text="Сбор товаров, динамика цен и готовый Excel-отчёт",
            anchor=tk.W,
            fill="#94A3B8",
            font=("Segoe UI", 10),
        )
        self.canvas.create_line(44, 162, SPLASH_W - 44, 162, fill="#334155", width=1)

        self.status_item = self.canvas.create_text(
            44,
            196,
            text="",
            anchor=tk.W,
            fill="#CBD5E1",
            font=("Segoe UI", 10),
        )
        self.hint_item = self.canvas.create_text(
            44,
            272,
            text="Esc — отмена",
            anchor=tk.W,
            fill="#64748B",
            font=("Segoe UI", 8),
        )

        self.bar_x = 44
        self.bar_y = 228
        self.bar_w = SPLASH_W - 88
        self.bar_h = 6
        r = self.bar_h / 2
        self.canvas.create_oval(self.bar_x, self.bar_y, self.bar_x + self.bar_h, self.bar_y + self.bar_h, fill="#1E293B", outline="")
        self.canvas.create_rectangle(self.bar_x + r, self.bar_y, self.bar_x + self.bar_w - r, self.bar_y + self.bar_h, fill="#1E293B", outline="")
        self.canvas.create_oval(self.bar_x + self.bar_w - self.bar_h, self.bar_y, self.bar_x + self.bar_w, self.bar_y + self.bar_h, fill="#1E293B", outline="")

        self.fill_oval_left = self.canvas.create_oval(0, 0, 0, 0, fill="#F97316", outline="")
        self.fill_rect = self.canvas.create_rectangle(0, 0, 0, 0, fill="#F97316", outline="")
        self.fill_oval_right = self.canvas.create_oval(0, 0, 0, 0, fill="#F97316", outline="")
        self._draw_progress(0.0)

    def _draw_progress(self, value: float) -> None:
        width = max(self.bar_h, self.bar_w * max(0.0, min(1.0, value / 100.0)))
        x0, y0, h = self.bar_x, self.bar_y, self.bar_h
        r = h / 2
        x1 = x0 + width
        self.canvas.coords(self.fill_oval_left, x0, y0, x0 + h, y0 + h)
        self.canvas.coords(self.fill_rect, x0 + r, y0, max(x0 + r, x1 - r), y0 + h)
        self.canvas.coords(self.fill_oval_right, max(x0, x1 - h), y0, x1, y0 + h)

    def _center_window(self) -> None:
        self.root.update_idletasks()
        screen_w = self.root.winfo_screenwidth()
        screen_h = self.root.winfo_screenheight()
        x = (screen_w - SPLASH_W) // 2
        y = (screen_h - SPLASH_H) // 2 - 30
        self.root.geometry(f"{SPLASH_W}x{SPLASH_H}+{x}+{y}")

    def _bind_events(self) -> None:
        self._drag_offset = (0, 0)
        self.canvas.bind("<ButtonPress-1>", self._start_drag)
        self.canvas.bind("<B1-Motion>", self._drag)
        self.root.bind("<Escape>", lambda *_: self.cancel())

    def _start_drag(self, event) -> None:
        self._drag_offset = (event.x, event.y)

    def _drag(self, event) -> None:
        x = self.root.winfo_x() + event.x - self._drag_offset[0]
        y = self.root.winfo_y() + event.y - self._drag_offset[1]
        self.root.geometry(f"+{x}+{y}")

    def _on_signal(self) -> None:
        self._terminate_server()
        os._exit(0)

    def cancel(self) -> None:
        self.cancelled = True
        self._terminate_server()
        self.root.destroy()

    def _terminate_server(self) -> None:
        if not self.started_server or not self.server_proc:
            return
        if self.server_proc.poll() is not None:
            return
        try:
            self.server_proc.terminate()
            self.server_proc.wait(timeout=4)
        except subprocess.TimeoutExpired:
            if os.name == "nt":
                subprocess.run(
                    ["taskkill", "/PID", str(self.server_proc.pid), "/T", "/F"],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    creationflags=CREATE_NO_WINDOW,
                )
            else:
                self.server_proc.kill()
        except OSError:
            pass
        finally:
            self.server_proc = None

    def set_status(self, text: str, progress: float) -> None:
        self.events.put(("status", text, progress))

    def set_error(self, message: str) -> None:
        self.events.put(("error", message))

    def start(self) -> None:
        self.root.after(16, self._tick)
        self.root.after(50, self._poll_events)
        self.root.deiconify()
        self._fade_in()
        threading.Thread(target=self._startup_worker, daemon=True).start()
        self.root.mainloop()

    def _fade_in(self, alpha: float = 0.0) -> None:
        if self.cancelled:
            return
        alpha = min(1.0, alpha + 0.08)
        self.root.attributes("-alpha", alpha)
        if alpha < 1.0:
            self.root.after(16, lambda: self._fade_in(alpha))

    def _fade_out(self, alpha: float = 1.0) -> None:
        if self.cancelled:
            return
        alpha = max(0.0, alpha - 0.07)
        self.root.attributes("-alpha", alpha)
        if alpha > 0.0:
            self.root.after(16, lambda: self._fade_out(alpha))
        else:
            self._after_splash_closed()

    def _after_splash_closed(self) -> None:
        if self.started_server and self.server_proc:
            self.root.withdraw()
            if self.browser_proc is not None:
                threading.Thread(target=self._watch_app_window, daemon=True).start()
            else:
                threading.Thread(target=self._watch_server_process, daemon=True).start()
        else:
            self.root.destroy()

    def _watch_app_window(self) -> None:
        try:
            self.browser_proc.wait()
        except OSError:
            pass
        self._terminate_server()
        if not self.cancelled:
            try:
                self.root.after(0, self.root.destroy)
            except tk.TclError:
                pass

    def _watch_server_process(self) -> None:
        try:
            self.server_proc.wait()
        except OSError:
            pass
        if not self.cancelled:
            try:
                self.root.after(0, self.root.destroy)
            except tk.TclError:
                pass

    def _tick(self) -> None:
        if self.cancelled:
            return
        elapsed = time.monotonic() - self.start_time
        diff = self.target_progress - self.progress
        if abs(diff) > 0.05:
            self.progress += diff * 0.06
        else:
            self.progress = self.target_progress

        if self.target_progress < 100:
            pulse = (math.sin(elapsed * 3.0) + 1.0) * 1.2
            display_progress = min(self.target_progress, self.progress + pulse)
        else:
            display_progress = 100.0

        self._draw_progress(display_progress)
        self.dot_phase = int(elapsed * 2.5) % 4
        dots = "." * self.dot_phase
        self.canvas.itemconfigure(self.status_item, text=f"{self.status_text}{dots}")
        self.root.after(16, self._tick)

    def _poll_events(self) -> None:
        if self.cancelled:
            return
        try:
            while True:
                event = self.events.get_nowait()
                if event[0] == "status":
                    _, text, progress = event
                    self.status_text = text
                    self.target_progress = progress
                elif event[0] == "done":
                    self.status_text = "Готово"
                    self.target_progress = 100.0
                    self.root.after(450, lambda: self._fade_out(1.0))
                elif event[0] == "error":
                    self._show_error(event[1])
                    return
        except queue.Empty:
            pass
        self.root.after(50, self._poll_events)

    def _show_error(self, message: str) -> None:
        self._terminate_server()
        self.root.withdraw()
        messagebox.showerror("Мониторинг каталога и цен", message, parent=self.root)
        self.root.destroy()

    def _startup_worker(self) -> None:
        try:
            self.set_status("Проверка окружения", 20)
            time.sleep(0.5)

            if not IS_FROZEN and not VENV_PYTHON.exists():
                self.set_error(
                    "Виртуальное окружение .venv не найдено.\n\n"
                    "Сначала выполните в терминале:\n"
                    "  python -m venv .venv\n"
                    "  .venv\\Scripts\\python.exe -m pip install -r requirements.txt"
                )
                return
            if not APP_PATH.exists():
                self.set_error(f"Файл приложения не найден: {APP_PATH}")
                return
            if self.cancelled:
                return

            if is_server_healthy():
                self.started_server = False
                self.set_status("Сервер уже запущен", 82)
                time.sleep(0.4)
            else:
                self.started_server = True
                self.set_status("Запуск сервера", 45)
                creationflags = CREATE_NO_WINDOW if os.name == "nt" else 0
                if IS_FROZEN:
                    server_cmd = [sys.executable, "--run-streamlit"]
                else:
                    server_cmd = [str(VENV_PYTHON), "-m", "streamlit"]
                server_cmd += [
                    "run",
                    str(APP_PATH),
                    "--server.headless=true",
                    f"--server.port={PORT}",
                    f"--server.address={HOST}",
                    "--browser.gatherUsageStats=false",
                ]
                self.server_proc = subprocess.Popen(
                    server_cmd,
                    cwd=str(BASE_DIR),
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    creationflags=creationflags,
                )

                deadline = time.monotonic() + 30.0
                while time.monotonic() < deadline:
                    if self.cancelled:
                        return
                    if self.server_proc.poll() is not None:
                        self.set_error("Сервер Streamlit завершился с ошибкой при запуске.")
                        return
                    if is_server_healthy():
                        break
                    remaining = deadline - time.monotonic()
                    ratio = 1.0 - max(0.0, remaining) / 30.0
                    self.set_status("Запуск сервера", 45 + ratio * 32)
                    time.sleep(0.35)
                else:
                    self.set_error("Сервер не ответил за 30 секунд. Попробуйте запустить run_web.bat для диагностики.")
                    return

            if self.cancelled:
                return
            self.set_status("Открытие приложения", 92)
            self.browser_proc = open_app_window(find_browser())
            elapsed = time.monotonic() - self.start_time
            remaining_splash = max(0.4, MIN_SPLASH_SECONDS - elapsed)
            time.sleep(remaining_splash)
            self.events.put(("done",))
        except Exception as exc:
            self.set_error(f"Ошибка при запуске: {exc}")


def main() -> int:
    os.chdir(BASE_DIR)
    lock = acquire_single_instance_lock()
    if lock is None:
        open_app_window(find_browser())
        return 0

    launcher = SplashLauncher()
    try:
        launcher.start()
    finally:
        launcher._terminate_server()
        lock.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
