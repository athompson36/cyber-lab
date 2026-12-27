"""Tests for device wizard, config wizard, map wizard, and project parsing/exports."""
from __future__ import annotations

import pathlib
import sys
import tempfile
import unittest
from unittest import mock

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
APP_DIR = REPO_ROOT / "inventory" / "app"
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))


class TestDevicesWizardsAndProjects(unittest.TestCase):
    """Cover device catalog/notes/scaffold, config presets, map wizard, and project parsers."""

    @classmethod
    def setUpClass(cls):
        import app as flask_app_mod
        cls.app = flask_app_mod.create_app({"TESTING": True})
        cls.client = cls.app.test_client()

    def test_device_catalog_structure_and_notes(self):
        resp_cat = self.client.get("/api/devices/catalog?q=beam")
        self.assertEqual(resp_cat.status_code, 200)
        self.assertIn("devices", resp_cat.get_json())

        resp_struct = self.client.get("/api/devices/t_beam_1w/structure")
        self.assertEqual(resp_struct.status_code, 200)
        self.assertEqual(resp_struct.get_json()["device_id"], "t_beam_1w")

        with self.client.get("/api/devices/ht_mesh_pocket_10000/notes/FLASHING_UF2.md") as resp_note:
            self.assertEqual(resp_note.status_code, 200)
            self.assertIn("UF2", resp_note.get_data(as_text=True))

        # Traversal in device notes blocked
        resp_trav = self.client.get("/api/devices/ht_mesh_pocket_10000/notes/../../CONTEXT.md")
        self.assertIn(resp_trav.status_code, (400, 404))

    def test_device_scaffold_in_isolated_workspace(self):
        import config

        with tempfile.TemporaryDirectory() as tmpdir:
            root = pathlib.Path(tmpdir)
            (root / "devices").mkdir()
            (root / "registry" / "devices").mkdir(parents=True)
            with mock.patch.object(config, "REPO_ROOT", str(root)):
                resp = self.client.post(
                    "/api/devices/scaffold",
                    json={
                        "device_id": "test_board_x1",
                        "name": "Test Board X1",
                        "vendor": "FS-Tech",
                        "mcu": "ESP32-S3",
                        "install_sdk": False,
                    },
                )
                self.assertEqual(resp.status_code, 200)
                self.assertTrue((root / "devices" / "test_board_x1" / "DEVICE_CONTEXT.md").is_file())
                self.assertTrue((root / "registry" / "devices" / "test_board_x1.json").is_file())

    def test_config_wizard_context_and_preset_roundtrip(self):
        import config

        resp_ctx = self.client.get("/api/config-wizard/context")
        self.assertEqual(resp_ctx.status_code, 200)
        ctx = resp_ctx.get_json()
        self.assertIn("devices", ctx)
        self.assertIn("rf_presets", ctx)

        with tempfile.TemporaryDirectory() as tmpdir:
            root = pathlib.Path(tmpdir)
            (root / "devices" / "demo_node" / "configs").mkdir(parents=True)
            with mock.patch.object(config, "REPO_ROOT", str(root)):
                resp_save = self.client.post(
                    "/api/config-wizard/presets",
                    json={
                        "device_id": "demo_node",
                        "firmware": "meshtastic",
                        "preset_name": "us_longfast",
                        "options": {"region": "US", "device_name": "Bench-1"},
                    },
                )
                self.assertEqual(resp_save.status_code, 200)

                resp_load = self.client.get("/api/config-wizard/presets/us_longfast?device_id=demo_node&firmware=meshtastic")
                self.assertEqual(resp_load.status_code, 200)
                self.assertEqual(resp_load.get_json()["options"]["region"], "US")

    def test_map_regions_and_estimate(self):
        resp_regions = self.client.get("/api/map/regions")
        self.assertEqual(resp_regions.status_code, 200)
        regions = resp_regions.get_json().get("regions") or []
        self.assertGreater(len(regions), 0)

        slug = regions[0]["slug"]
        resp_est = self.client.get(f"/api/map/estimate?region={slug}&min_zoom=6&max_zoom=8")
        self.assertEqual(resp_est.status_code, 200)
        self.assertGreater(resp_est.get_json()["tile_count"], 0)

    def test_project_ai_parsers_and_exports(self):
        import project_ops
        from routes.projects import parse_bom_from_ai_text, parse_design_from_ai_text

        reply = (
            'Here is your design.\n'
            'BOM: [{"name": "ESP32-S3", "part_number": "ESP32S3", "quantity": 1}]\n'
            'DESIGN: {"pin_outs": [{"pin": "GPIO8", "function": "SDA", "notes": "OLED"}], '
            '"wiring": [{"from": "MCU.GPIO8", "to": "OLED.SDA", "net": "I2C_SDA"}], '
            '"schematic": "I2C bus", "enclosure": "80x60x25mm box"}'
        )
        bom = parse_bom_from_ai_text(reply)
        design = parse_design_from_ai_text(reply)
        self.assertEqual(len(bom), 1)
        self.assertEqual(bom[0]["part_number"], "ESP32S3")
        self.assertEqual(design["pin_outs"][0]["pin"], "GPIO8")
        self.assertEqual(design["enclosure"], "80x60x25mm box")

        with tempfile.TemporaryDirectory() as tmpdir:
            with mock.patch.object(project_ops, "PROJECT_PROPOSALS_DIR", tmpdir):
                pid = project_ops.save_proposal({
                    "title": "Export Test",
                    "parts_bom": bom,
                    "pin_outs": design["pin_outs"],
                    "wiring": design["wiring"],
                    "schematic": design["schematic"],
                    "enclosure": design["enclosure"],
                })
                for endpoint in (
                    f"/api/projects/{pid}/bom/digikey",
                    f"/api/projects/{pid}/bom/mouser",
                    f"/api/projects/{pid}/export/pinout",
                    f"/api/projects/{pid}/export/wiring",
                    f"/api/projects/{pid}/export/schematic",
                    f"/api/projects/{pid}/export/enclosure",
                ):
                    r = self.client.get(endpoint)
                    self.assertEqual(r.status_code, 200, f"Failed {endpoint}")


if __name__ == "__main__":
    unittest.main()
