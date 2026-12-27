"""Tests for Cyberdeck Manager CLI (Typer commands and registry loaders)."""
from __future__ import annotations

import pathlib
import sys
import unittest

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


class TestCyberdeckRegistry(unittest.TestCase):
    """Test JSON device, firmware, and RF preset loaders (stdlib only)."""

    def test_load_devices_and_firmware(self):
        from cyberdeck_cli import registry

        devices = registry.load_devices()
        self.assertIn("t_beam_1w", devices)
        self.assertIn("ht_mesh_pocket_10000", devices)
        self.assertEqual(devices["t_beam_1w"]["capability"]["flash_size"], "16MB")

        fw = registry.load_firmware()
        self.assertIn("meshcore", fw)
        self.assertIn("meshtastic", fw)

        presets = registry.load_rf_presets()
        self.assertIsInstance(presets, list)
        self.assertGreaterEqual(len(presets), 1)


class TestCyberdeckCliCommands(unittest.TestCase):
    """Test Typer CLI subcommands via CliRunner."""

    @classmethod
    def setUpClass(cls):
        try:
            from typer.testing import CliRunner
            from cyberdeck_cli.main import app as cli_app
        except ImportError as e:
            raise unittest.SkipTest(f"Typer CLI dependencies not installed: {e}")
        cls.runner = CliRunner()
        cls.cli_app = cli_app

    def test_device_list_show_compat(self):
        res_list = self.runner.invoke(self.cli_app, ["device", "list"])
        self.assertEqual(res_list.exit_code, 0)
        self.assertIn("t_beam_1w", res_list.stdout)

        res_show = self.runner.invoke(self.cli_app, ["device", "show", "t_beam_1w"])
        self.assertEqual(res_show.exit_code, 0)
        self.assertIn("16MB", res_show.stdout)

        res_compat = self.runner.invoke(self.cli_app, ["device", "compat", "t_beam_1w"])
        self.assertEqual(res_compat.exit_code, 0)
        self.assertIn("meshcore", res_compat.stdout)

    def test_firmware_list_show_variants(self):
        res_list = self.runner.invoke(self.cli_app, ["firmware", "list"])
        self.assertEqual(res_list.exit_code, 0)
        self.assertIn("meshtastic", res_list.stdout)

        res_show = self.runner.invoke(self.cli_app, ["firmware", "show", "meshcore"])
        self.assertEqual(res_show.exit_code, 0)
        self.assertIn("meshcore-dev/MeshCore", res_show.stdout)

        res_var = self.runner.invoke(self.cli_app, ["firmware", "variants", "meshtastic"])
        self.assertEqual(res_var.exit_code, 0)
        self.assertIn("t-beam-1w", res_var.stdout)

    def test_map_list_and_estimate(self):
        res_list = self.runner.invoke(self.cli_app, ["map", "list"])
        self.assertEqual(res_list.exit_code, 0)

        res_est = self.runner.invoke(self.cli_app, ["map", "estimate", "north_dakota", "-z", "8", "-Z", "10"])
        if res_est.exit_code != 0:
            # Fall back to first slug from regions.json if north_dakota slug differs
            from scripts.map_wizard import wizard_list_regions
            regions = wizard_list_regions().get("regions") or []
            if regions:
                slug = regions[0]["slug"]
                res_est = self.runner.invoke(self.cli_app, ["map", "estimate", slug, "-z", "6", "-Z", "8"])
        self.assertEqual(res_est.exit_code, 0)
        self.assertIn("Tile count", res_est.stdout)


if __name__ == "__main__":
    unittest.main()
