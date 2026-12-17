"""Optional one-time publisher for a clean, extracted source archive."""
from pathlib import Path
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
NAME = "audi-tt-8s-gauge"
# Intentionally explicit. Never upload a capture, firmware dump, or extra file.
FILES = (".gitattributes .gitignore README.md TT8S.html "
         "app/ble.js app/core.js app/ui.js app/index.template.html app/style.css "
         "profiles/tt8s-extended.vehicle.json profiles/tt8s-first.vehicle.json "
         "docs/bring-up.md docs/development.md firmware/sdkconfig.tt-v3 firmware/upstream.json "
         "docs/adapter.md hardware/obd-c3.json "
         "tests/compile_profiles.c tests/core.test.js tests/page.test.js "
         "tools/build_display.py tools/check_upstream.py tools/generate.js tools/publish_private.py").split()


def publish():
    if not all(shutil.which(tool) for tool in ("gh", "git")):
        raise SystemExit("Install Git and GitHub CLI first.")
    owner = subprocess.check_output(
        ["gh", "api", "user", "--jq", ".login"], text=True).strip()
    if not owner:
        raise SystemExit("Sign in with gh auth login first.")
    repo = owner + "/" + NAME
    print("Create private GitHub repository", repo)
    print("Only the original project paths will be included.")
    if input("Type the displayed owner/name to publish, or Enter to cancel. ").strip() != repo:
        return
    with tempfile.TemporaryDirectory() as tmp:
        dest = Path(tmp) / NAME
        for file in FILES:
            source = ROOT / file
            if source.resolve() != source or not source.is_file():
                raise SystemExit("Missing path or symbolic link " + file)
            (dest / file).parent.mkdir(exist_ok=True, parents=True)
            shutil.copyfile(source, dest / file)
        def cmd(*args):
            subprocess.run(args, cwd=dest, check=True)
        cmd("git", "init", "-b", "main")
        cmd("git", "add", "--", *FILES)
        cmd("git", "-c", f"user.name={owner}", "-c", f"user.email={owner}@users.noreply.github.com",
            "commit", "-m", "feat: start TT 8S gauge profiles and read-only telemetry logger")
        cmd("gh", "repo", "create", repo, "--private", "--source=.", "--remote=origin", "--push")
        print("Uploaded to https://github.com/" + repo)


if __name__ == "__main__":
    publish()
