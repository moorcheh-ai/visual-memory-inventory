"""Local checks for the generated Community Brick. No board or token required."""
import ast
from pathlib import Path
import sys
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[1]
PKG = ROOT / "src/moorcheh/visual_memory"
sys.path.insert(0, str(ROOT / "src"))


class CommunityBrickTests(unittest.TestCase):
    def test_metadata_and_images(self):
        config = yaml.safe_load((PKG / "brick_config.yaml").read_text(encoding="utf-8"))
        self.assertEqual(config["id"], "moorcheh:visual_memory")
        self.assertEqual(config["supported_boards"], ["ventunoq"])
        for field in ("version", "author", "author_handle", "brick_repo", "license"):
            self.assertTrue(config[field])
        compose = yaml.safe_load((PKG / "brick_compose.yaml").read_text(encoding="utf-8"))
        for service in compose["services"].values():
            self.assertRegex(service["image"], r"@sha256:[0-9a-f]{64}$")
            self.assertNotIn("build", service)

    def test_python_sources_are_standalone(self):
        for path in PKG.rglob("*.py"):
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            for node in ast.walk(tree):
                if isinstance(node, ast.ImportFrom):
                    self.assertNotIn((node.module or "").split(".")[0], ("access_app", "core"))
                if isinstance(node, ast.Import):
                    for item in node.names:
                        self.assertNotIn(item.name.split(".")[0], ("access_app", "core"))
        self.assertTrue((PKG / "_runtime/access_app/static/license.html").is_file())

    def test_license_functions_match_working_app(self):
        def functions(path):
            tree = ast.parse(path.read_text(encoding="utf-8-sig"))
            return {node.name: ast.dump(node) for node in tree.body if isinstance(node, ast.FunctionDef)}

        original = functions(ROOT / "access_app/license.py")
        packaged = functions(PKG / "_runtime/access_app/license.py")
        for name in ("save_license", "sync_existing_license", "host_license_path", "license_paths"):
            self.assertEqual(original[name], packaged[name])
        self.assertNotIn("_sync_to_edge_service", packaged)

    def test_license_uses_working_file_mounts(self):
        compose = yaml.safe_load((PKG / "brick_compose.yaml").read_text(encoding="utf-8"))
        mounts = compose["services"]["moorcheh-license-init"]["volumes"]
        self.assertIn("/home/arduino/ArduinoApps/${COMPOSE_PROJECT_NAME:-visual-memory-inventory}/data:/appdata", mounts)


if __name__ == "__main__":
    unittest.main()
