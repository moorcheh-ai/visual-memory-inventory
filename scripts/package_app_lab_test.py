"""Build a self-contained App Lab import ZIP with an app-local Visual Memory Brick."""
from pathlib import Path
import subprocess
import zipfile

ROOT = Path(__file__).resolve().parents[1]
BRICK = ROOT / "src/moorcheh/visual_memory"
DEMO = ROOT / "examples/visual_memory_demo"
OUTPUT = ROOT / "dist/visual-memory-app-lab-test.zip"


def main() -> None:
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
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(OUTPUT, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, data in sorted(files.items()):
            archive.writestr("visual-memory-inventory/" + name, data)
    print(f"Created {OUTPUT} ({len(files)} files)")


if __name__ == "__main__":
    main()
