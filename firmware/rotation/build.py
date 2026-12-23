"""Build only the TT8S display application in an isolated ESP-IDF work tree."""
import hashlib
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys

here = Path(__file__).resolve().parent
gauge = here.parents[1]
base = Path(os.environ["LOCALAPPDATA"]) / "TT8S"
source, target = base / "s3-continuum6", base / "s3-rotation"
out = gauge / "build/s3-rotation"
original = "1933b81d-U1-C06a"
version = original + "-R1a"


def prepare():
    if (source / "version.txt").read_text().strip() != original:
        raise RuntimeError("Expected the installed Continuum 06a source")
    if not target.exists():
        shutil.copytree(source, target, ignore=lambda p, items:
                        {"b", "build-06.log", "configure-06.log"} if Path(p) == source else set())
    for rel in ("version.txt", "main/CMakeLists.txt"):
        src, dst = source / rel, target / rel
        prev = src.read_bytes()
        if prev.count(original.encode()) != 1:
            raise RuntimeError("Unexpected build metadata: " + rel)
        desired = prev.replace(original.encode(), version.encode())
        if dst.read_bytes() in (prev, prev.replace(original.encode(), (original+"-R1").encode())):
            dst.write_bytes(desired)
        elif dst.read_bytes() != desired:
            raise RuntimeError("Unexpected local edits: " + rel)


def build():
    # Reuse the pinned SDK and compiler environment without changing the old build.
    builder = runpy.run_path(str(here.parent / "continuum6/build-continuum6.py"))

    def check():
        builder["verify_inputs"]()
        for name in ("sdkconfig", "sdkconfig.tt-v3", "partitions.csv", "dependencies.lock"):
            if (target / name).read_bytes() != (source / name).read_bytes():
                raise RuntimeError("Changed configuration: " + name)

    def run(log, *cmd):
        print("Running", *cmd, flush=True)
        with (target / log).open("wb") as stream:
            result = subprocess.run(cmd, cwd=target, env=builder["env"], stdout=stream,
                                    stderr=subprocess.STDOUT)
        lines = (target / log).read_text(encoding="utf-8", errors="replace").splitlines()
        for line in lines[-20 if result.returncode else -4:]:
            print(line[:500], flush=True)
        result.check_returncode()

    check()
    run("configure-R1.log", builder["cm"], "-G", "Ninja", "-S", ".", "-B", "b",
        "-DESP_PLATFORM=1", "-DIDF_TARGET=esp32s3", "-DPYTHON="+builder["py"].as_posix(),
        "-DSDKCONFIG_DEFAULTS=sdkconfig.defaults;sdkconfig.tt-v3")
    run("build-R1.log", builder["ninja"], "-C", "b", "-j", "9", "app", "partition-table")
    check()
    part = "b/partition_table/partition-table.bin"
    if (target / part).read_bytes() != (source / part).read_bytes():
        raise RuntimeError("Partition mismatch")
    image = (target / "b/obd_brz_gauge.bin").read_bytes()
    if (len(image) > 0x300000 or image[48:80].split(b"\0")[0] != version.encode()
            or hashlib.sha256(image[:-32]).digest() != image[-32:]):
        raise RuntimeError("Invalid rotation image")
    out.mkdir(exist_ok=True, parents=True)
    dest = out / "display-app-r1a.bin"
    dest.write_bytes(image)
    digest = hashlib.sha256(image).hexdigest()
    (out / "SHA256SUMS.txt").write_text(f"{digest}  {dest.name}\n", encoding="ascii")
    print(dest, len(image), digest)


if __name__ == "__main__":
    prepare()
    from integrate import apply
    apply(source, target)
    if "--prepare" not in sys.argv:
        build()
