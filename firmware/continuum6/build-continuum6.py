"""Local HW3 Continuum 06 app-only build. No serial access or upload commands."""
import argparse
import hashlib
import os
from pathlib import Path
import subprocess
import sys

base = Path(os.environ["LOCALAPPDATA"]) / "TT8S"
app = base / "s3-continuum6"
out = app / "b"
old = base / "s3-oemplus"
idf = base / "s3-pio/packages/framework-espidf"
tools = base / "s3-tools"
venv = base / "s3env"
py = venv / "Scripts/python.exe"
cm = base / "pio/packages/tool-cmake/bin/cmake.exe"
ninja = base / "pio/packages/tool-ninja/ninja.exe"
env = os.environ.copy()
env.update(
    ESP_ROM_ELF_DIR=str(base/"pio/packages/tool-esp-rom-elfs"), IDF_PATH=str(idf), IDF_TOOLS_PATH=str(tools), IDF_PYTHON_ENV_PATH=str(venv),
    IDF_TARGET="esp32s3", VIRTUAL_ENV=str(venv), ESP_IDF_VERSION="5.5",
    PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1",
    PATH=os.pathsep.join([str(py.parent),str(tools/"xtensa-esp-elf/bin"),str(cm.parent),
                          str(ninja.parent),str(base/"pio/packages/toolchain-esp32ulp/bin"),env["PATH"]]))
def checked(file,*cmd):
    log=app/file
    print("Running",*cmd,"in",app,flush=True)
    with log.open("wb") as f:
        rc=subprocess.run(cmd,cwd=app,env=env,stdout=f,stderr=subprocess.STDOUT).returncode
    text=log.read_text('utf-8',errors='replace').splitlines()
    if rc:
        print(*[line[:500] for line in text[-28:]],sep="\n")
        raise SystemExit(f"Build failed. Check {log}")
    print(*[line[:300] for line in text[-6:]],sep="\n", flush=True)

def hash_file(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def verify_inputs():
    for fn in ("sdkconfig","sdkconfig.tt-v3","partitions.csv","dependencies.lock"):
        if hash_file(app/fn) != hash_file(old/fn):
            raise SystemExit(f"{fn} differs from U1 source")
    if hash_file(app/"sdkconfig")!="063d5f5e2e5c9a0662d52c64c615d0d35d658a32578dfe3a12124908308548b2":
        raise SystemExit("Unexpected U1 sdkconfig")

if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--configure",action="store_true",help="rerun CMake to pick up any new source files")
    ap.add_argument("--jobs",default=9,type=int)
    args=ap.parse_args()
    verify_inputs()
    if args.configure or not (out/"build.ninja").is_file():
        checked("configure-06.log",cm,"-G","Ninja","-S",".","-B","b","-DESP_PLATFORM=1",
                "-DIDF_TARGET=esp32s3","-DPYTHON="+py.as_posix(),
                "-DSDKCONFIG_DEFAULTS=sdkconfig.defaults;sdkconfig.tt-v3")
    checked("build-06.log",ninja,"-C","b","-j",str(args.jobs),"app","partition-table")
    verify_inputs()
    if hash_file(out/"partition_table/partition-table.bin")!=hash_file(old/"b/partition_table/partition-table.bin"):
        raise SystemExit("Partition table differs from U1")
    image=out/"obd_brz_gauge.bin"
    if image.stat().st_size > 0x300000:
        raise SystemExit("Image is too large")
    print("HW3 configuration and partition table match U1")
    print(image,image.stat().st_size,"bytes",hash_file(image),flush=True)

