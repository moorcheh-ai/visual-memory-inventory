import importlib.util
from pathlib import Path
import tempfile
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
