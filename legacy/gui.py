import logging
import os
import queue
import subprocess
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, scrolledtext, ttk

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.exporter import export_to_excel
from src.parser import BookParser

BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_URL = "https://books.toscrape.com/catalogue/page-1.html"
OUTPUT_PATH = BASE_DIR / "data" / "result.xlsx"


class QueueLogHandler(logging.Handler):
    def __init__(self, log_queue: queue.Queue) -> None:
        super().__init__()
        self.log_queue = log_queue

    def emit(self, record: logging.LogRecord) -> None:
        self.log_queue.put(("log", self.format(record)))


class ParserApp(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("Парсер каталога книг — books.toscrape.com")
        self.geometry("720x500")
        self.minsize(600, 420)

        self.log_queue: queue.Queue = queue.Queue()
        self._setup_logging()
        self._build_ui()
        self.after(100, self._poll_queue)

    def _setup_logging(self) -> None:
        handler = QueueLogHandler(self.log_queue)
        handler.setFormatter(
            logging.Formatter("%(asctime)s | %(message)s", datefmt="%H:%M:%S")
        )
        root_logger = logging.getLogger()
        root_logger.setLevel(logging.INFO)
        root_logger.addHandler(handler)

    def _build_ui(self) -> None:
        main_frame = ttk.Frame(self, padding=12)
        main_frame.pack(fill=tk.BOTH, expand=True)

        ttk.Label(main_frame, text="URL страницы каталога:").grid(
            row=0, column=0, sticky=tk.W, pady=(0, 4)
        )
        self.url_var = tk.StringVar(value=DEFAULT_URL)
        ttk.Entry(main_frame, textvariable=self.url_var).grid(
            row=1, column=0, columnspan=2, sticky=tk.EW, pady=(0, 10)
        )

        ttk.Label(main_frame, text="Количество страниц:").grid(
            row=2, column=0, sticky=tk.W, pady=(0, 4)
        )
        self.pages_var = tk.StringVar(value="3")
        ttk.Spinbox(
            main_frame, from_=1, to=100, textvariable=self.pages_var, width=10
        ).grid(row=3, column=0, sticky=tk.W, pady=(0, 12))

        buttons_frame = ttk.Frame(main_frame)
        buttons_frame.grid(row=3, column=1, sticky=tk.E, pady=(0, 12))

        self.start_button = ttk.Button(
            buttons_frame,
            text="Собрать данные в Excel",
            command=self.start_parsing,
        )
        self.start_button.pack(side=tk.LEFT, padx=(0, 8))

        self.open_button = ttk.Button(
            buttons_frame,
            text="Открыть результат",
            command=self.open_result,
        )
        self.open_button.pack(side=tk.LEFT)

        ttk.Label(main_frame, text="Статус и журнал выполнения:").grid(
            row=4, column=0, columnspan=2, sticky=tk.W, pady=(0, 4)
        )

        self.log_text = scrolledtext.ScrolledText(
            main_frame, state=tk.DISABLED, wrap=tk.WORD, font=("Consolas", 9)
        )
        self.log_text.grid(row=5, column=0, columnspan=2, sticky=tk.NSEW)

        self.status_var = tk.StringVar(value="Готов к работе")
        ttk.Label(main_frame, textvariable=self.status_var, foreground="#333333").grid(
            row=6, column=0, columnspan=2, sticky=tk.W, pady=(8, 0)
        )

        main_frame.columnconfigure(0, weight=1)
        main_frame.columnconfigure(1, weight=1)
        main_frame.rowconfigure(5, weight=1)

        self._append_log(
            "Укажите URL и количество страниц, затем нажмите «Собрать данные в Excel».\n"
            f"Результат будет сохранён в: {OUTPUT_PATH}\n"
        )

    def _append_log(self, message: str) -> None:
        self.log_text.configure(state=tk.NORMAL)
        self.log_text.insert(tk.END, message + "\n")
        self.log_text.see(tk.END)
        self.log_text.configure(state=tk.DISABLED)

    def _poll_queue(self) -> None:
        try:
            while True:
                event = self.log_queue.get_nowait()
                kind = event[0]
                if kind == "log":
                    self._append_log(event[1])
                elif kind == "done":
                    count, path = event[1], event[2]
                    self.status_var.set(f"Готово! Собрано {count} товаров.")
                    self.start_button.configure(state=tk.NORMAL)
                    messagebox.showinfo(
                        "Готово",
                        f"Собрано {count} товаров.\nФайл сохранён:\n{path}",
                        parent=self,
                    )
                elif kind == "error":
                    error_message = event[1]
                    self.status_var.set("Произошла ошибка. Подробности в журнале.")
                    self.start_button.configure(state=tk.NORMAL)
                    messagebox.showerror("Ошибка", error_message, parent=self)
        except queue.Empty:
            pass
        self.after(100, self._poll_queue)

    def start_parsing(self) -> None:
        url = self.url_var.get().strip()
        if not url.startswith(("http://", "https://")):
            messagebox.showerror(
                "Некорректный URL",
                "Введите корректный адрес страницы (начинается с https://).",
                parent=self,
            )
            return

        try:
            pages = int(self.pages_var.get())
            if pages < 1:
                raise ValueError
        except ValueError:
            messagebox.showerror(
                "Некорректное число",
                "Количество страниц должно быть целым числом не меньше 1.",
                parent=self,
            )
            return

        self.start_button.configure(state=tk.DISABLED)
        self.status_var.set("Идёт сбор данных... Не закрывайте окно.")
        self._append_log("-" * 60)
        threading.Thread(
            target=self._parse_worker, args=(url, pages), daemon=True
        ).start()

    def _parse_worker(self, url: str, pages: int) -> None:
        try:
            parser = BookParser(base_url=url, delay=1.0)
            books = parser.parse(max_pages=pages, start_url=url)
            if not books:
                raise ValueError("Товары не найдены. Проверьте URL и доступность сайта.")
            output_path = export_to_excel(books, OUTPUT_PATH)
            self.log_queue.put(("log", f"Файл сохранён: {output_path}"))
            self.log_queue.put(("done", len(books), str(output_path)))
        except Exception as exc:
            logging.getLogger(__name__).error("Ошибка: %s", exc)
            self.log_queue.put(("error", str(exc)))

    def open_result(self) -> None:
        if not OUTPUT_PATH.exists():
            messagebox.showinfo(
                "Файл не найден",
                "Файл data/result.xlsx ещё не создан. Сначала соберите данные.",
                parent=self,
            )
            return

        try:
            if sys.platform == "win32":
                os.startfile(str(OUTPUT_PATH))
            elif sys.platform == "darwin":
                subprocess.Popen(["open", str(OUTPUT_PATH)])
            else:
                subprocess.Popen(["xdg-open", str(OUTPUT_PATH)])
        except OSError as exc:
            messagebox.showerror(
                "Не удалось открыть файл", str(exc), parent=self
            )


def main() -> None:
    if sys.platform == "win32":
        try:
            import ctypes

            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except (AttributeError, OSError):
            pass

    os.chdir(BASE_DIR)
    app = ParserApp()
    app.mainloop()


if __name__ == "__main__":
    main()
