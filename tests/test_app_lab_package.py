import ast
import importlib.util
import sys
import tempfile
from types import SimpleNamespace
from unittest.mock import patch
from pathlib import Path
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("app_lab_packager", ROOT / "scripts/package_app_lab_test.py")
packager = importlib.util.module_from_spec(spec)
spec.loader.exec_module(packager)


class AppLabPackageTests(unittest.TestCase):
    def test_registry_id_is_rejected_for_local_brick(self):
        with self.assertRaises(ValueError):
            packager.check_local_manifest(b"bricks:\n  - moorcheh:visual_memory:\n", b"id: visual_memory\n")

    def test_opencv_bootstrap_rejects_system_cv2(self):
        source = (ROOT / "examples/visual_memory_demo/python/main.py").read_text()
        function = next(node for node in ast.parse(source).body
                        if isinstance(node, ast.FunctionDef) and node.name == "_load_dnn_opencv")
        with tempfile.TemporaryDirectory(dir=ROOT) as directory:
            root = Path(directory)
            import platform
            target = root / ".cache/visual-memory-opencv" / (
                f"{sys.implementation.cache_tag}-{platform.machine()}-4.13.0.92"
            )
            (target / "cv2").mkdir(parents=True)
            (target / "cv2/__init__.py").touch()
            wrong = SimpleNamespace(__version__="4.14.0", __file__="/system/cv2/__init__.py")
            namespace = {"ROOT": root, "Path": Path, "sys": sys}
            exec(compile(ast.Module(body=[function], type_ignores=[]), "<bootstrap>", "exec"), namespace)
            with patch.dict(sys.modules, {"cv2": wrong}), patch.object(sys, "path", sys.path.copy()):
                with self.assertRaisesRegex(RuntimeError, "requires OpenCV"):
                    namespace["_load_dnn_opencv"]()

    def test_opencv_pin_matches_across_exports(self):
        for name in (
            "python/requirements.txt",
            "bricks/visual_memory/requirements.txt",
            "src/moorcheh/visual_memory/requirements.txt",
            "examples/visual_memory_demo/python/requirements.txt",
        ):
            with self.subTest(name=name):
                self.assertIn("opencv-python-headless==4.13.0.92", (ROOT / name).read_text().splitlines())

    def test_source_zip_uses_local_manifest(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as temp:
            original = packager.OUTPUT
            try:
                packager.OUTPUT = Path(temp) / "test.zip"
                packager.build_source_zip()
                with zipfile.ZipFile(packager.OUTPUT) as archive:
                    packager.check_local_manifest(
                        archive.read("visual-memory-inventory/app.yaml"),
                        archive.read("visual-memory-inventory/bricks/visual_memory/brick_config.yaml"),
                    )
                    self.assertIsNone(archive.testzip())
            finally:
                packager.OUTPUT = original
