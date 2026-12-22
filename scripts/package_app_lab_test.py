"""Build an App Lab test ZIP or preserve a known-working App Lab baseline."""
import argparse
from pathlib import Path
import re
import shutil
import subprocess
import zipfile

ROOT = Path(__file__).resolve().parents[1]
BRICK = ROOT / "src/moorcheh/visual_memory"
DEMO = ROOT / "examples/visual_memory_demo"
OUTPUT = ROOT / "dist/visual-memory-app-lab-test.zip"


def check_local_manifest(app: bytes, brick: bytes) -> None:
    """An app-local Brick must use the same ID in both manifests."""
    app_text = app.decode("utf-8-sig")
    brick_text = brick.decode("utf-8-sig")
    if not re.search(r"(?m)^\s*-\s+visual_memory:\s*$", app_text):
        raise ValueError("App must reference the local visual_memory Brick")
    if not re.search(r"(?m)^id:\s*visual_memory\s*$", brick_text):
        raise ValueError("Local Brick must have id: visual_memory")


def preserve_baseline(source: Path) -> None:
    """Copy a working export byte for byte, without rewriting its license flow."""
    output = OUTPUT.with_name("visual-memory-AppLab-brick-baseline.zip")
    with zipfile.ZipFile(source) as archive:
        names = archive.namelist()
        apps = [n for n in names if n.endswith("/app.yaml")]
        if len(apps) != 1:
            raise ValueError("Expected exactly one App Lab app in the baseline ZIP")
        prefix = apps[0][:-len("app.yaml")]
        check_local_manifest(archive.read(apps[0]), archive.read(prefix + "bricks/visual_memory/brick_config.yaml"))
        for required in ("python/main.py", "bricks/visual_memory/__init__.py",
                         "bricks/visual_memory/brick_compose.yaml"):
            archive.getinfo(prefix + required)
        if archive.testzip() is not None:
            raise ValueError("Baseline ZIP failed its integrity check")
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    if source.resolve() != output.resolve():
        shutil.copyfile(source, output)
    print(f"Preserved baseline at {output}")


def build_source_zip() -> None:
    tracked = subprocess.check_output(
        ["git", "ls-files", "-z", "--", "src/moorcheh/visual_memory", "examples/visual_memory_demo",
         "app.yaml", "bricks/visual_memory/brick_config.yaml"],
        cwd=ROOT,
    ).decode().split("\0")
    files: dict[str, bytes] = {}
    for relative in tracked:
        if not relative:
            continue
        source = ROOT / relative
        if source.is_relative_to(BRICK):
            target = Path("bricks/visual_memory") / source.relative_to(BRICK)
            if target.name == "brick_config.yaml":
                data = (ROOT / "bricks/visual_memory/brick_config.yaml").read_bytes()
            else:
                data = source.read_bytes()
                if source.suffix in (".py", ".md"):
                    data = data.replace(b"moorcheh.visual_memory", b"visual_memory")
        elif source.is_relative_to(DEMO):
            target = source.relative_to(DEMO)
            # The demo uses the registry ID. The app-local export uses app.yaml
            # from the repository root and must never be overwritten by it.
            if target.as_posix() == "app.yaml":
                continue
            data = source.read_bytes()
            if target.as_posix() == "python/main.py":
                data = data.replace(b"moorcheh.visual_memory", b"visual_memory")
        elif relative == "app.yaml":
            target = Path("app.yaml")
            data = source.read_bytes()
        else:
            continue
        files[target.as_posix()] = data

    required = ("app.yaml", "python/main.py", "python/requirements.txt",
                "bricks/visual_memory/__init__.py", "bricks/visual_memory/brick_config.yaml",
                "bricks/visual_memory/brick_compose.yaml", "sketch/sketch.ino", "sketch/sketch.yaml")
    for name in required:
        if name not in files:
            raise RuntimeError(f"Missing required tracked file: {name}")
    check_local_manifest(files["app.yaml"], files["bricks/visual_memory/brick_config.yaml"])
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(OUTPUT, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, data in sorted(files.items()):
            archive.writestr("visual-memory-inventory/" + name, data)
    print(f"Created {OUTPUT} ({len(files)} files)")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path, help="Preserve a known-working App Lab ZIP unchanged")
    args = parser.parse_args()
    if args.baseline:
        preserve_baseline(args.baseline)
    else:
        build_source_zip()
