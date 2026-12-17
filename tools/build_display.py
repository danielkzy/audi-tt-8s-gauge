"""Build the pinned ESP32-S3 V3 screen in a new work directory. Never flash."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
LOCK = json.loads((ROOT / "firmware/upstream.json").read_text())
CONFIG = ROOT / "firmware/sdkconfig.tt-v3"


def run(*args, directory=None):
    return subprocess.check_output(args, cwd=directory, text=True).strip()


def build():
    if not os.environ.get("IDF_PATH") or not shutil.which("git"):
        sys.exit("Open an activated ESP-IDF 5.5.3 shell with Git, then retry. Nothing was changed.")
    idf = Path(os.environ["IDF_PATH"]) / "tools/idf.py"
    if not idf.is_file():
        sys.exit("ESP-IDF tools/idf.py not found.")
    version = run(sys.executable, idf, "--version")
    if not re.search(r"\bv?" + re.escape(LOCK["esp_idf"]) + r"(?![\d.])", version):
        sys.exit(f"Expected IDF {LOCK['esp_idf']}, got {version}")
    target = LOCK["target"]
    if os.getenv("IDF_TARGET", target) != target:
        sys.exit("Use an ESP32-S3 IDF shell.")
    parent = ROOT / "build"
    parent.mkdir(exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix="screen-", dir=parent))
    print("Build directory", folder, flush=True)
    subprocess.run(["git", "clone", "--no-checkout", LOCK["repository"], folder], check=True)
    subprocess.run(["git", "checkout", "--detach", LOCK["revision"]], cwd=folder, check=True)
    if run("git", "rev-parse", "HEAD", directory=folder) != LOCK["revision"]:
        sys.exit("Unexpected upstream revision.")
    if (folder / "sdkconfig").exists():
        sys.exit("Unexpected existing sdkconfig. Check the upstream revision.")
    settings = CONFIG.read_text().splitlines()
    with (folder / "sdkconfig.defaults").open("a", encoding="utf8") as f:
        f.write("\n" + "\n".join(settings) + "\n")
    env = dict(os.environ, IDF_TARGET=target)
    for cmd in ("reconfigure", "build"):
        subprocess.run([sys.executable, idf, cmd], cwd=folder, env=env, check=True)
        config = (folder / "sdkconfig").read_text().splitlines()
        for choice in [line for line in settings if line.startswith("CONFIG_")] + [
            'CONFIG_IDF_TARGET="esp32s3"', 'CONFIG_ESPTOOLPY_FLASHSIZE_16MB=y']:
            if choice not in config:
                sys.exit("Build settings mismatch. Missing " + choice)
    print("Screen build complete. No serial port was opened and no device was flashed.")


if __name__ == "__main__":
    build()
