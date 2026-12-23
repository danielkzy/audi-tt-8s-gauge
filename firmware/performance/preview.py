"""Run the P1 page with an LVGL 8.4 software display and synthetic readings."""
import os
import struct
import subprocess
import zlib
from pathlib import Path

here = Path(__file__).resolve().parent
root = here.parents[1]
out = root / "build/performance-preview"
out.mkdir(exist_ok=True, parents=True)
base = Path(os.environ["LOCALAPPDATA"]) / "TT8S/s3-rotation"
lv = base / "managed_components/lvgl__lvgl"
cache = root / "build/rotation-ui-test/cache"
zig = root / ".venv/Lib/site-packages/ziglang/zig.exe"
flags = ["-DLV_CONF_SKIP", "-DLV_KCONFIG_IGNORE", "-DLV_FONT_MONTSERRAT_16=1",
         "-DLV_FONT_DEFAULT=&lv_font_montserrat_16", "-DLV_MEM_SIZE=262144",
         "-I"+str(lv), "-I"+str(here), "-g0", "-O0"]
assets = sorted(cache.glob("o/*/*"),key=lambda p:p.stat().st_mtime)
files = {p.name:p for p in assets if p.name.startswith(("ui_","lv_")) or p.name=="crt2.obj" or p.suffix==".lib"}
assert "lv_obj.obj" in files and "crt2.obj" in files, "Build the rotation UI test first"
font = out/"ui_font_FontTypoderSize56.c"
font.write_text((base/"main/export_path/fonts"/font.name).read_text(encoding="utf-8").replace("../ui.h","lvgl.h"), encoding="utf-8")
for f in (here/"test_dial.c", font):
    obj = out/f.with_suffix(".obj").name
    subprocess.run([zig,"cc",*flags,"-c",f,"-o",obj],cwd=out,check=True)
    files[obj.name]=obj
subprocess.run([zig,"lld-link","-lldmingw","/subsystem:console","/out:dial.exe","/threads:2","/entry:mainCRTStartup",
                *sorted(files.values(),key=lambda p:p.suffix==".lib")],cwd=out,check=True)
subprocess.run([out/"dial.exe"],cwd=out,check=True)

def chunk(t,d):
    return struct.pack(">I",len(d))+t+d+struct.pack(">I",zlib.crc32(t+d))

for name in ("boost","ignition","vacuum","offline","range"):
    d=(out/(name+".raw")).read_bytes()
    assert len(d)==360*360*3
    pixels=b"".join(b"\x00"+d[i:i+1080] for i in range(0,len(d),1080))
    (out/(name+".png")).write_bytes(b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR",struct.pack(">IIBBBBB",360,360,8,2,0,0,0))
                                     +chunk(b"IDAT",zlib.compress(pixels))+chunk(b"IEND",b""))
