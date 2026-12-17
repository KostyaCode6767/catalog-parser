import importlib.metadata as metadata
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
BUILD_DIR = BASE_DIR / "build"
DIST_DIR = BASE_DIR / "dist"
APP_DIR = DIST_DIR / "CatalogPriceMonitor"
EXE_NAME = "Мониторинг цен.exe"
APP_DIR = DIST_DIR / EXE_NAME[:-4]
ZIP_PATH = DIST_DIR / "Мониторинг-цен-Windows.zip"

RUNTIME_PACKAGES = [
    "streamlit",
    "altair",
    "pyarrow",
    "pandas",
    "numpy",
    "openpyxl",
    "pillow",
    "requests",
    "beautifulsoup4",
    "python-dotenv",
    "tornado",
    "protobuf",
    "click",
    "rich",
    "packaging",
    "jinja2",
    "gitpython",
    "watchdog",
    "tenacity",
    "toml",
    "cachetools",
    "blinker",
    "pydeck",
]


def collect_streamlit_metadata_packages() -> list[str]:
    packages = set()
    for req in metadata.requires("streamlit") or []:
        if "extra ==" in req:
            continue
        name = re.split(r"[<>=!~;\s\[]", req.strip())[0]
        if name:
            packages.add(name)
    for pkg in RUNTIME_PACKAGES:
        try:
            metadata.version(pkg)
            packages.add(pkg)
        except metadata.PackageNotFoundError:
            continue
    return sorted(packages)


def run_pyinstaller() -> None:
    if APP_DIR.exists():
        shutil.rmtree(APP_DIR)

    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onedir",
        "--windowed",
        f"--name={EXE_NAME[:-4]}",
        f"--icon={BASE_DIR / 'assets' / 'app_icon.ico'}",
        f"--distpath={DIST_DIR}",
        f"--workpath={BUILD_DIR}",
        f"--specpath={BUILD_DIR}",
        "--collect-all=streamlit",
        "--collect-all=pyarrow",
        "--collect-all=altair",
        "--collect-submodules=src",
        "--hidden-import=src.parser",
        "--hidden-import=src.exporter",
        "--hidden-import=src.history",
        "--hidden-import=src.notifier",
        "--hidden-import=bs4",
        "--hidden-import=dotenv",
        "--hidden-import=openpyxl",
        "--hidden-import=PIL.Image",
        "--hidden-import=PIL.ImageDraw",
        "--hidden-import=PIL.ImageFilter",
        "--hidden-import=PIL.ImageTk",
        "--hidden-import=PIL.ImageFont",
        "--hidden-import=PIL.ImageEnhance",
    ]

    for pkg in collect_streamlit_metadata_packages():
        cmd.append(f"--copy-metadata={pkg}")

    cmd.append(str(BASE_DIR / "desktop_entry.py"))
    print("Running PyInstaller...", flush=True)
    subprocess.run(cmd, cwd=str(BASE_DIR), check=True)


def copy_runtime_files() -> None:
    for item in ("app.py", "src", "assets", ".streamlit", "examples"):
        src = BASE_DIR / item
        dst = APP_DIR / item
        if not src.exists():
            continue
        if dst.exists():
            if dst.is_dir():
                shutil.rmtree(dst)
            else:
                dst.unlink()
        if src.is_dir():
            shutil.copytree(src, dst, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        else:
            shutil.copy2(src, dst)

    (APP_DIR / "data").mkdir(exist_ok=True)
    readme_text = (
        "Мониторинг каталога и цен — Windows-версия\r\n"
        "==========================================\r\n\r\n"
        "1. Запустите файл «Мониторинг цен.exe» двойным щелчком.\r\n"
        "   Устанавливать Python и дополнительные программы не нужно.\r\n"
        "2. Дождитесь заставки — интерфейс откроется в отдельном окне.\r\n"
        "3. Вставьте ссылку на каталог и нажмите «Проверить цены».\r\n"
        "4. Готовые отчёты (result.xlsx и result.csv) сохраняются в папку data рядом с программой.\r\n"
        "5. Чтобы выключить программу, просто закройте её окно.\r\n\r\n"
        "Примечание: при первом запуске Windows SmartScreen может показать предупреждение\r\n"
        "для нового файла — нажмите «Подробнее» → «Выполнить в любом случае».\r\n"
    )
    (APP_DIR / "ПРОЧТИ_МЕНЯ.txt").write_bytes(b"\xef\xbb\xbf" + readme_text.encode("utf-8"))


def make_zip() -> None:
    if ZIP_PATH.exists():
        ZIP_PATH.unlink()
    print(f"Creating {ZIP_PATH.name}...", flush=True)
    with zipfile.ZipFile(ZIP_PATH, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6, allowZip64=True) as zf:
        for file in sorted(APP_DIR.rglob("*")):
            if file.is_file():
                arcname = Path(APP_DIR.name) / file.relative_to(APP_DIR)
                zf.write(file, arcname.as_posix())


def main() -> None:
    run_pyinstaller()
    copy_runtime_files()
    make_zip()
    size_mb = ZIP_PATH.stat().st_size / (1024 * 1024)
    print(f"Build complete: {ZIP_PATH} ({size_mb:.1f} MB)")


if __name__ == "__main__":
    main()
