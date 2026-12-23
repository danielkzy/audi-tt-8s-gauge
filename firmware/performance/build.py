"""Build the P1 HW3 app in a separate copy of the installed R1a source. No USB."""
from pathlib import Path
import hashlib
import os
import runpy
import shutil
import subprocess
import sys

here = Path(__file__).resolve().parent
root = here.parents[1]
base = Path(os.environ["LOCALAPPDATA"]) / "TT8S"
source = base / "s3-rotation"
target = base / "s3-performance"
out = root / "build/s3-performance"
original = "1933b81d-U1-C06a-R1a"
version = original + "-P1"
sdk = runpy.run_path(str(here.parent / "continuum6/build-continuum6.py"))


def verify():
    sdk["verify_inputs"]()
    for name in ("sdkconfig", "sdkconfig.tt-v3", "partitions.csv", "dependencies.lock"):
        if (target/name).read_bytes() != (source/name).read_bytes():
            raise RuntimeError("Changed configuration: " + name)


def prepare(warm=False):
    if (source/"version.txt").read_text().strip() != original:
        raise RuntimeError("Expected R1a")
    if not target.exists():
        shutil.copytree(source, target, ignore=lambda p, items: {
            f for f in items if f == "b" or f.endswith(".log")} if Path(p) == source else set())
    if (target/"version.txt").read_text().strip() not in (original, version):
        raise RuntimeError("Unexpected work tree")
    verify()
    if warm:
        return
    # Always start from R1a including any files touched by a previous local build.
    shutil.copytree(source/"main", target/"main", dirs_exist_ok=True)
    for name in ("version.txt", "main/CMakeLists.txt"):
        raw = (source/name).read_bytes()
        assert raw.count(original.encode()) == 1
        (target/name).write_bytes(raw.replace(original.encode(), version.encode()))
    for name in ("tt_perf_data.c", "tt_perf_data.h", "tt_performance.c", "tt_performance.h"):
        shutil.copyfile(here/name, target/"main/export_path"/name)
    import navigation, row_choices
    navigation.apply(source, target)
    row_choices.apply(source, target)
    for name in ("docs/USER_GUIDE.md", "docs/USER_GUIDE.en.md", "CHANGELOG.md", "CHANGELOG.en.md"):
        old = (source/name).read_text(encoding="utf-8")
        note = ("TT 8S P1 · CHART → PERFORMANCE → SYSTEM. Performance replaces the tyre screen and is selectable under BOOT PAGE. TEMP and INFO offer MAP, BARO, ignition advance and bank 1 fuel trims. BOOST uses fresh MAP minus BARO on TT 8S CHHC. The connections menu retains ELM327 and HUB."
                if ".en." in name else "TT 8S P1 · CHART → PERFORMANCE → SYSTEM。性能页替代胎压页，可在 BOOT PAGE 中选择。TEMP 和 INFO 可选 MAP、BARO、点火提前角及第 1 排长短期燃油修正。TT 8S CHHC 的 BOOST 使用有效的 MAP 减 BARO。连接菜单保留 ELM327 和 HUB。")
        (target/name).write_text(note + "\n\n" + old,encoding="utf-8")


def run(name, *args):
    print("Running",name, flush=True)
    log = target/(name+".log")
    with log.open("wb") as stream:
        rc = subprocess.call(args, cwd=target, env=sdk["env"], stdout=stream, stderr=subprocess.STDOUT)
    lines = log.read_text(encoding="utf-8", errors="replace").splitlines()
    print(*[s[:400] for s in lines[-28 if rc else -4:]],sep="\n",flush=True)
    if rc:
        raise SystemExit(rc)


def build(warm=False):
    run("configure-p1",sdk["cm"],"-G","Ninja","-S",".","-B","b","-DESP_PLATFORM=1",
        "-DIDF_TARGET=esp32s3","-DPYTHON="+sdk["py"].as_posix(),
        "-DSDKCONFIG_DEFAULTS=sdkconfig.defaults;sdkconfig.tt-v3")
    run("build-p1",sdk["ninja"],"-C","b","-j","9","app","partition-table")
    verify()
    if warm:
        return
    part = "b/partition_table/partition-table.bin"
    assert (target/part).read_bytes() == (source/part).read_bytes()
    image = (target/"b/obd_brz_gauge.bin").read_bytes()
    assert len(image) <= 0x300000 and image[48:80].split(b"\0")[0] == version.encode()
    assert hashlib.sha256(image[:-32]).digest() == image[-32:]
    out.mkdir(exist_ok=True,parents=True)
    dest = out/"display-app-p1.bin"
    dest.write_bytes(image)
    digest = hashlib.sha256(image).hexdigest()
    (out/"SHA256SUMS.txt").write_text(f"{digest}  {dest.name}\n",encoding="ascii")
    print(dest, len(image), digest)


if __name__ == "__main__":
    warm = "--warm" in sys.argv
    prepare(warm)
    if "--prepare" not in sys.argv:
        build(warm)
