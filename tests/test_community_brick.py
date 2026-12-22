"""Local checks for the generated Community Brick. No board or token required."""
import ast
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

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

    def test_license_sync_uses_configured_endpoint(self):
        from moorcheh.visual_memory._runtime.access_app import license as licensing
        with patch.dict(os.environ, {"MOORCHEH_LICENSE_SYNC_URL": "http://example.invalid/license"}):
            with patch.object(licensing, "urlopen") as open_url:
                open_url.return_value.__enter__.return_value.status = 200
                self.assertTrue(licensing._sync_to_edge_service("test-token-not-a-real-license"))
                request = open_url.call_args.args[0]
                self.assertEqual(request.full_url, "http://example.invalid/license")
                self.assertEqual(request.get_method(), "POST")
                self.assertEqual(request.data, b"test-token-not-a-real-license")


if __name__ == "__main__":
    unittest.main()
