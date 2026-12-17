import multiprocessing
import sys
import traceback
from pathlib import Path


def _run_streamlit() -> int:
    if getattr(sys, "frozen", False):
        log_dir = Path(sys.executable).resolve().parent / "data"
    else:
        log_dir = Path(__file__).resolve().parent / "data"
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = open(log_dir / "streamlit_server.log", "a", encoding="utf-8", buffering=1)

    if sys.stdout is None:
        sys.stdout = log_file
    if sys.stderr is None:
        sys.stderr = log_file

    try:
        from streamlit.web import bootstrap

        if getattr(sys, "frozen", False):
            app_path = str(Path(sys.executable).resolve().parent / "app.py")
        else:
            app_path = str(Path(__file__).resolve().parent / "app.py")

        flag_options = {
            "global.developmentMode": False,
            "server.headless": True,
            "server.port": 8501,
            "server.address": "127.0.0.1",
            "browser.gatherUsageStats": False,
        }
        bootstrap.load_config_options(flag_options)
        bootstrap.run(app_path, False, [], flag_options)
        return 0
    except SystemExit as exc:
        return int(exc.code or 0)
    except Exception:
        traceback.print_exc()
        return 1


def _self_test() -> int:
    import importlib.metadata as metadata
    import re

    packages = {
        "streamlit",
        "pandas",
        "openpyxl",
        "pillow",
        "requests",
        "beautifulsoup4",
        "pyarrow",
        "starlette",
        "uvicorn",
    }
    for req in metadata.requires("streamlit") or []:
        if "extra ==" not in req:
            packages.add(re.split(r"[<>=!~;\s\[]", req.strip())[0])

    for pkg in sorted(packages):
        metadata.version(pkg)

    import openpyxl  # noqa: F401
    import pandas  # noqa: F401
    import streamlit  # noqa: F401
    from PIL import Image  # noqa: F401
    from streamlit.web import bootstrap  # noqa: F401

    from src.exporter import export_to_csv, export_to_excel  # noqa: F401
    from src.history import compare_and_update_history  # noqa: F401
    from src.notifier import send_telegram_report  # noqa: F401
    from src.parser import BookParser  # noqa: F401

    print("SELF_TEST_OK")
    return 0


def main() -> int:
    multiprocessing.freeze_support()

    if "--run-streamlit" in sys.argv:
        sys.argv.remove("--run-streamlit")
        return _run_streamlit()
    if "--self-test" in sys.argv:
        return _self_test()

    from launcher import main as launcher_main

    return launcher_main()


if __name__ == "__main__":
    sys.exit(main())
