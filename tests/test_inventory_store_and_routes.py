"""Unit and integration tests for unified YAML <-> SQLite inventory store and inventory routes."""
from __future__ import annotations

import os
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

import yaml

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
APP_DIR = REPO_ROOT / "inventory" / "app"
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))


class TestInventoryStoreAndRoutes(unittest.TestCase):
    """Verify bidirectional YAML <-> SQLite sync and inventory REST endpoints in isolation."""

    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self.tmpdir.name)
        self.items_dir = self.root / "inventory" / "items"
        self.items_dir.mkdir(parents=True)
        self.db_path = str(self.root / "inventory" / "inventory.db")

        (self.items_dir / "controllers.yaml").write_text(
            "# Controllers header\nitems:\n"
            "  - id: test_esp32\n"
            "    name: Test ESP32 Board\n"
            "    manufacturer: Espressif\n"
            "    part_number: ESP32-S3-DEV\n"
            "    quantity: 2\n"
            "    location: Bench A\n"
            "    specs:\n"
            "      mcu: ESP32-S3\n"
            "    notes: Initial note\n"
            "    used_in: []\n"
            "    tags: [esp32]\n",
            encoding="utf-8",
        )
        (self.items_dir / "components.yaml").write_text(
            "# Components header\nitems:\n"
            "  - id: res_10k\n"
            "    name: 10k Resistor\n"
            "    manufacturer: Yageo\n"
            "    part_number: RC0603FR-0710KL\n"
            "    quantity: 50\n"
            "    location: Drawer 1\n"
            "    specs: {}\n"
            "    notes: ''\n"
            "    used_in: []\n"
            "    tags: [resistor]\n",
            encoding="utf-8",
        )
        (self.items_dir / "sensors.yaml").write_text("# Sensors\nitems: []\n", encoding="utf-8")

        import app as flask_app_mod
        self.app = flask_app_mod.create_app({"TESTING": True})
        self.client = self.app.test_client()

    def tearDown(self):
        self.tmpdir.cleanup()

    def test_put_item_syncs_back_to_yaml_and_survives_rebuild(self):
        import config
        from services import inventory_store

        with (
            mock.patch.object(config, "REPO_ROOT", str(self.root)),
            mock.patch.object(config, "get_database_path", return_value=self.db_path),
        ):
            count = inventory_store.sync_db_from_yaml(self.db_path)
            self.assertEqual(count, 2)

            # Edit item via HTTP PUT (including moving category controller -> sensor)
            resp = self.client.put(
                "/api/items/test_esp32",
                json={
                    "name": "Updated ESP32 Sensor Node",
                    "category": "sensor",
                    "quantity": 7,
                    "notes": "Persisted across DB rebuilds",
                },
            )
            self.assertEqual(resp.status_code, 200)
            body = resp.get_json()
            self.assertEqual(body["quantity"], 7)
            self.assertEqual(body["category"], "sensor")

            # Verify YAML files reflect the category move and updated quantity
            ctrl_yaml = yaml.safe_load((self.items_dir / "controllers.yaml").read_text(encoding="utf-8"))
            sens_yaml = yaml.safe_load((self.items_dir / "sensors.yaml").read_text(encoding="utf-8"))
            self.assertEqual([i["id"] for i in ctrl_yaml["items"]], [])
            self.assertEqual([i["id"] for i in sens_yaml["items"]], ["test_esp32"])
            self.assertEqual(sens_yaml["items"][0]["quantity"], 7)

            # Rebuild DB from YAML and confirm UI edit is preserved (no split-brain loss)
            rebuilt = inventory_store.sync_db_from_yaml(self.db_path)
            self.assertEqual(rebuilt, 2)
            resp_after = self.client.get("/api/items/test_esp32")
            self.assertEqual(resp_after.status_code, 200)
            self.assertEqual(resp_after.get_json()["quantity"], 7)
            self.assertEqual(resp_after.get_json()["notes"], "Persisted across DB rebuilds")

    def test_add_from_bom_appears_immediately_in_sqlite_and_yaml(self):
        import config
        import project_ops
        from services import inventory_store

        prop_dir = str(self.root / "proposals")
        os.makedirs(prop_dir, exist_ok=True)

        with (
            mock.patch.object(config, "REPO_ROOT", str(self.root)),
            mock.patch.object(config, "get_database_path", return_value=self.db_path),
            mock.patch.object(project_ops, "PROJECT_PROPOSALS_DIR", prop_dir),
        ):
            inventory_store.sync_db_from_yaml(self.db_path)
            pid = project_ops.save_proposal({
                "title": "Mesh Node",
                "parts_bom": [{"name": "BME280 Breakout", "part_number": "BME280-MOD", "quantity": 3}],
            })

            resp = self.client.post(
                "/api/inventory/from-bom",
                json={"project_id": pid, "bom_index": 0, "category": "sensor"},
            )
            self.assertEqual(resp.status_code, 200)

            # Immediately searchable in SQLite without running build_db.py
            resp_search = self.client.get("/api/items?q=BME280&category=sensor")
            self.assertEqual(resp_search.status_code, 200)
            items = resp_search.get_json()["items"]
            self.assertEqual(len(items), 1)
            self.assertEqual(items[0]["part_number"], "BME280-MOD")
            self.assertEqual(items[0]["quantity"], 3)

            # Also written to sensors.yaml
            sens_yaml = yaml.safe_load((self.items_dir / "sensors.yaml").read_text(encoding="utf-8"))
            self.assertTrue(any(i["part_number"] == "BME280-MOD" for i in sens_yaml["items"]))

    def test_items_filter_sort_manufacturers_and_sync_endpoint(self):
        import config
        from services import inventory_store

        with (
            mock.patch.object(config, "REPO_ROOT", str(self.root)),
            mock.patch.object(config, "get_database_path", return_value=self.db_path),
        ):
            resp_sync = self.client.post("/api/inventory/sync")
            self.assertEqual(resp_sync.status_code, 200)
            self.assertEqual(resp_sync.get_json()["count"], 2)

            resp_mfr = self.client.get("/api/items/manufacturers")
            self.assertEqual(resp_mfr.get_json()["manufacturers"], ["Espressif", "Yageo"])

            resp_cat = self.client.get("/api/categories")
            self.assertEqual(resp_cat.get_json()["categories"], ["component", "controller"])

            resp_sorted = self.client.get("/api/items?sort=quantity&order=desc")
            ids = [it["id"] for it in resp_sorted.get_json()["items"]]
            self.assertEqual(ids, ["res_10k", "test_esp32"])


if __name__ == "__main__":
    unittest.main()
