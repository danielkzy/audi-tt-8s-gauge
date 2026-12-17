"""Host-side verification against a local upstream checkout. No serial devices used."""
import argparse
from pathlib import Path
import json
import subprocess
import tempfile
import jsonschema

ROOT = Path(__file__).resolve().parents[1]
CORE = ["vp_common", "vp_compile", "vp_defaults", "vp_builtin_generic",
        "vp_rpn", "vp_rpn_json", "vp_validate"]


def verify(source, cjson, exhaustive):
    main = source / "main"
    engine = main / "vehicle"
    schema = json.loads((source / "contracts/vehicle-profile.schema.json").read_text())
    validator = jsonschema.Draft202012Validator(schema)
    profiles = sorted((ROOT / "profiles").glob("*.vehicle.json"))
    assert len(profiles) == 2
    for file in profiles:
        validator.validate(json.loads(file.read_text()))
    with tempfile.TemporaryDirectory() as tmp:
        binary = Path(tmp) / "validate"
        subprocess.run(["cc", "-std=c99", "-Wall", "-Wextra", "-O2",
                        "-I", main, "-I", engine, "-I", cjson,
                        ROOT / "tests/compile_profiles.c",
                        *[engine / (name + ".c") for name in CORE],
                        main / "app_obd_dsp/signal_registry.c", cjson / "cJSON.c",
                        "-lm", "-o", binary], check=True)
        subprocess.run([binary, *profiles], check=True)
        if exhaustive:
            subprocess.run(["node", "-e", """
                const tt=require('./app/core.js'), fs=require('node:fs'), path=require('node:path');
                const opt=tt.channels.slice(2);
                for(let mask=0; mask < (1<<opt.length); mask++) {
                    const selected=tt.first.concat(opt.filter((c,i)=>mask & (1<<i)));
                    fs.writeFileSync(path.join(process.argv[1],mask+'.json'),
                                     JSON.stringify(tt.profile(selected,'matched'),null,2));
                }
            """, tmp], check=True, cwd=ROOT)
            matched = sorted(Path(tmp).glob("*.json"))
            assert len(matched) == 2048
            for i in range(0, len(matched), 48):
                subprocess.run([binary, *matched[i:i+48]], check=True, stdout=subprocess.DEVNULL)
            print(f"All {len(matched)} detected profiles passed the host engine.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("upstream", type=Path, help="Pinned SkyGauge root")
    parser.add_argument("cjson", type=Path, help="cJSON source directory, tested with v1.7.18")
    parser.add_argument("--all", action="store_true", help="Exercise all 2,048 optional PID combinations")
    opts = parser.parse_args()
    verify(opts.upstream.resolve(), opts.cjson.resolve(), opts.all)
