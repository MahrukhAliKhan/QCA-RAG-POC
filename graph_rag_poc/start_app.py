import logging
import os
import subprocess
import sys
import time
from pathlib import Path

from dotenv import load_dotenv


def main() -> None:
    # Ensure we run from project root
    root = Path(__file__).resolve().parent
    os.chdir(root)

    load_dotenv()

    logging.basicConfig(
        level=os.getenv("LOG_LEVEL", "INFO"),
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )
    logger = logging.getLogger("start_app")

    python_exe = sys.executable
    logger.info("Using Python interpreter: %s", python_exe)

    processes: list[subprocess.Popen] = []

    try:
        # Start FastAPI (uvicorn)
        api_cmd = [
            python_exe,
            "-m",
            "uvicorn",
            "app.main:app",
            "--host",
            "0.0.0.0",
            "--port",
            "8000",
        ]
        logger.info("Starting FastAPI (uvicorn) on http://localhost:8000")
        api_proc = subprocess.Popen(api_cmd)
        processes.append(api_proc)

        # Give API a moment to start
        time.sleep(2)

        # Start Streamlit UI
        ui_cmd = [
            python_exe,
            "-m",
            "streamlit",
            "run",
            "streamlit_app.py",
            "--server.port",
            "8501",
        ]
        logger.info("Starting Streamlit UI on http://localhost:8501")
        ui_proc = subprocess.Popen(ui_cmd)
        processes.append(ui_proc)

        # Wait for Streamlit process to exit (Ctrl+C in terminal to stop)
        ui_proc.wait()
    except KeyboardInterrupt:
        logger.info("Shutting down processes (Ctrl+C received)")
    finally:
        for proc in processes:
            if proc.poll() is None:
                proc.terminate()


if __name__ == "__main__":
    main()

