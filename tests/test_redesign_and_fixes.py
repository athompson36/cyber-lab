"""Regression tests for the 5-room redesign and all 8 fixes from Notes for Andrew."""
from __future__ import annotations

import os
import pathlib
import sys
import tempfile
import time
import unittest
from unittest import mock

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
APP_DIR = REPO_ROOT / "inventory" / "app"
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


class TestFlashSafetyAndMacGuard(unittest.TestCase):
    """Items #1 and #8: binary-content flash address detection & swapped-board MAC protection."""

    @classmethod
    def setUpClass(cls):
        import app as flask_app_mod
        cls.app = flask_app_mod.create_app({"TESTING": True})
        cls.client = cls.app.test_client()

    def test_flash_addr_from_contents_detects_all_image_types_and_rejects_garbage(self):
        import flash_ops

        with tempfile.TemporaryDirectory() as tmpdir:
            # 1. Full image with partition table magic 0xAA 0x50 at offset 0x8000 -> 0x0
            full_bin = pathlib.Path(tmpdir) / "full.bin"
            buf = bytearray(0x9000)
            buf[0] = 0xE9
            buf[0x8000] = 0xAA
            buf[0x8001] = 0x50
            full_bin.write_bytes(bytes(buf))
            self.assertEqual(flash_ops.flash_addr_from_contents(str(full_bin)), "0x0")

            # 2. App-only image starting with 0xE9 without partition table -> 0x10000
            app_bin = pathlib.Path(tmpdir) / "app.bin"
            app_bin.write_bytes(b"\xe9" + b"\x00" * 4095)
            self.assertEqual(flash_ops.flash_addr_from_contents(str(app_bin)), "0x10000")

            # 3. NVS-sized backup (0x6000 bytes) -> 0x9000
            nvs_bin = pathlib.Path(tmpdir) / "nvs.bin"
            nvs_bin.write_bytes(b"\xff" * 0x6000)
            self.assertEqual(flash_ops.flash_addr_from_contents(str(nvs_bin)), "0x9000")

            # 4. Random / corrupt file -> None (NEVER falls back to 0x0)
            bad_bin = pathlib.Path(tmpdir) / "not_firmware.bin"
            bad_bin.write_bytes(b"hello world not a firmware image")
            self.assertIsNone(flash_ops.flash_addr_from_contents(str(bad_bin)))

    def test_restore_and_flash_refuse_unrecognized_binary_instead_of_0x0(self):
        import config
        import flash_ops
        from routes import flash as flash_routes

        with tempfile.TemporaryDirectory() as tmpdir:
            root = pathlib.Path(tmpdir)
            backups = root / "artifacts" / "backups"
            backups.mkdir(parents=True)
            bad = backups / "corrupt.bin"
            bad.write_bytes(b"definitely-not-esp32-image")
            rel_bad = "artifacts/backups/corrupt.bin"

            with (
                mock.patch.object(config, "REPO_ROOT", str(root)),
                mock.patch.object(config, "ARTIFACTS_DIR", str(root / "artifacts")),
                mock.patch.object(flash_routes, "_release_port"),
                mock.patch.object(flash_ops, "_esptool") as mock_esptool,
            ):
                r_restore = self.client.post(
                    "/api/flash/restore",
                    data={"port": "/dev/cu.usbmodem1", "device_id": "t_beam_1w", "path": rel_bad},
                )
                self.assertEqual(r_restore.status_code, 400)
                self.assertIn("not look like a valid", (r_restore.get_json().get("error") or "").lower())

                r_flash = self.client.post(
                    "/api/flash/flash",
                    data={"port": "/dev/cu.usbmodem1", "device_id": "t_beam_1w", "path": rel_bad},
                )
                self.assertEqual(r_flash.status_code, 400)
                self.assertIn("not look like a valid", (r_flash.get_json().get("error") or "").lower())
                mock_esptool.assert_not_called()

    def test_build_job_aborts_flash_when_board_mac_changed(self):
        import config
        import flash_ops
        from services import build_jobs

        with tempfile.TemporaryDirectory() as tmpdir:
            art_dir = pathlib.Path(tmpdir) / "artifacts" / "t_beam_1w" / "meshcore" / "2026-12-28"
            art_dir.mkdir(parents=True)
            fw = art_dir / "firmware.factory.bin"
            buf = bytearray(0x9000)
            buf[0] = 0xE9
            buf[0x8000] = 0xAA
            buf[0x8001] = 0x50
            fw.write_bytes(bytes(buf))
            rel_fw = os.path.relpath(str(fw), tmpdir)

            with (
                mock.patch.object(config, "REPO_ROOT", tmpdir),
                mock.patch.object(config, "ARTIFACTS_DIR", str(pathlib.Path(tmpdir) / "artifacts")),
                mock.patch.object(build_jobs, "_run_container_build_streaming", return_value=(True, rel_fw)),
                mock.patch.object(flash_ops, "detect_chip_on_port", return_value=("esp32s3", "ESP32-S3")),
                mock.patch.object(flash_ops, "last_mac", return_value="11:22:33:44:55:66"),
                mock.patch.object(flash_ops, "flash_firmware") as mock_flash,
            ):
                ok, job = build_jobs.start_build_job(
                    device_id="t_beam_1w",
                    firmware_id="meshcore",
                    env_name="T_Beam_1W_SX1262_repeater",
                    flash_after=True,
                    port="/dev/cu.usbmodem1",
                    expected_mac="aa:bb:cc:dd:ee:ff",
                )
                self.assertTrue(ok)
                for _ in range(60):
                    snap = job.to_dict(include_logs=False)
                    if snap["status"] in ("succeeded", "failed"):
                        break
                    time.sleep(0.05)
                snap = job.to_dict(include_logs=False)
                # Build succeeds and saves artifact, while flash is safely aborted on MAC mismatch
                self.assertEqual(snap["status"], "succeeded")
                self.assertFalse(snap["flashed"])
                self.assertIn("different board", (snap.get("flash_error") or "").lower())
                mock_flash.assert_not_called()


class TestEduNumericGradingFix(unittest.TestCase):
    """Item #2: wrong numbers must never receive full marks."""

    def test_wrong_number_does_not_get_full_marks(self):
        from modules.edu.grading import pregrade_submission

        assignment = {
            "id": "quiz_num",
            "title": "Power & RF Quiz",
            "rubric": [
                {"question_id": "Q1", "prompt": "Power for 12V at 3A?", "expected_answer": "36 watts", "max_points": 10},
                {"question_id": "Q2", "prompt": "US LoRa band?", "expected_answer": "915 MHz", "max_points": 10},
                {"question_id": "Q3", "prompt": "Two-wire serial bus?", "expected_answer": "I2C", "max_points": 10},
            ],
        }

        wrong = pregrade_submission(
            assignment=assignment,
            student_id="stu_wrong",
            student_name="Wrong Student",
            ocr_result={"text": "Q1: 12 watts\nQ2: 868 MHz\nQ3: SPI"},
        )
        q1, q2, q3 = wrong["questions"]
        self.assertLess(q1["points_awarded"], 10.0)
        self.assertLessEqual(q1["points_awarded"], 2.0)
        self.assertTrue(q1["needs_review"])
        self.assertIn("36", q1["feedback"])
        self.assertLess(q2["points_awarded"], 10.0)
        self.assertEqual(q3["points_awarded"], 0.0)

        right = pregrade_submission(
            assignment=assignment,
            student_id="stu_right",
            student_name="Right Student",
            ocr_result={"text": "Q1: 36.0 watts\nQ2: 915 MHz\nQ3: I2C"},
        )
        self.assertEqual(right["total_score"], 30.0)
        self.assertEqual(right["percentage"], 100.0)


class TestAuthStatusAndItemsAndBomMerge(unittest.TestCase):
    """Items #3, #4, #6, #7 and redesigned POST /api/items."""

    @classmethod
    def setUpClass(cls):
        import app as flask_app_mod
        cls.app = flask_app_mod.create_app({"TESTING": True})
        cls.client = cls.app.test_client()

    def test_auth_status_endpoint_and_bearer_unlock(self):
        with mock.patch.dict(os.environ, {"CYBER_LAB_API_TOKEN": ""}):
            r = self.client.get("/api/auth/status")
            self.assertEqual(r.status_code, 200)
            self.assertFalse(r.get_json()["token_required"])
            self.assertTrue(r.get_json()["authenticated"])

        with mock.patch.dict(os.environ, {"CYBER_LAB_API_TOKEN": "lab-secret-key"}):
            r_unauth = self.client.get("/api/auth/status")
            self.assertTrue(r_unauth.get_json()["token_required"])
            self.assertFalse(r_unauth.get_json()["authenticated"])

            r_ok = self.client.get("/api/auth/status", headers={"Authorization": "Bearer lab-secret-key"})
            self.assertTrue(r_ok.get_json()["token_required"])
            self.assertTrue(r_ok.get_json()["authenticated"])

    def test_post_api_items_and_bom_arrival_merges_existing_quantity(self):
        import config
        import project_ops
        from services import inventory_store

        with tempfile.TemporaryDirectory() as tmpdir:
            root = pathlib.Path(tmpdir)
            items_dir = root / "inventory" / "items"
            items_dir.mkdir(parents=True)
            proposals_dir = root / "artifacts" / "project_proposals"
            proposals_dir.mkdir(parents=True)
            db_path = root / "inventory" / "inventory.db"
            (items_dir / "sensors.yaml").write_text("items: []\n", encoding="utf-8")

            with (
                mock.patch.object(config, "REPO_ROOT", str(root)),
                mock.patch.object(config, "get_database_path", return_value=str(db_path)),
                mock.patch.object(project_ops, "PROJECT_PROPOSALS_DIR", str(proposals_dir)),
                mock.patch.dict(os.environ, {"CYBER_LAB_DATA_DIR": "", "CYBER_LAB_API_TOKEN": ""}),
            ):
                inventory_store.sync_db_from_yaml(str(db_path))

                # Redesign POST /api/items adds a new part
                r_create = self.client.post(
                    "/api/items",
                    json={"name": "BME280 Breakout", "category": "sensor", "part_number": "BME280-I2C", "quantity": 2},
                )
                self.assertEqual(r_create.status_code, 201)
                created_id = r_create.get_json()["id"]

                # Save a project containing a BOM row matching that part_number
                pid = project_ops.save_proposal({
                    "title": "Weather Node",
                    "parts_bom": [{"name": "BME280 Sensor Module", "part_number": "BME280-I2C", "quantity": 3}],
                })

                # Arriving BOM row increments quantity instead of duplicating
                r_bom = self.client.post(
                    "/api/inventory/from-bom",
                    json={"project_id": pid, "bom_index": 0, "category": "sensor"},
                )
                self.assertEqual(r_bom.status_code, 200)
                bom_data = r_bom.get_json()
                self.assertTrue(bom_data.get("ok"))
                self.assertIn("5", bom_data.get("message") or "")

                # Verify only 1 row in SQLite with quantity 5
                r_list = self.client.get("/api/items")
                items = r_list.get_json()["items"]
                self.assertEqual(len(items), 1)
                self.assertEqual(items[0]["id"], created_id)
                self.assertEqual(items[0]["quantity"], 5)

                # Verify rebuild from YAML preserves merged count (YAML stayed in sync!)
                inventory_store.sync_db_from_yaml(str(db_path))
                r_list2 = self.client.get("/api/items")
                items2 = r_list2.get_json()["items"]
                self.assertEqual(len(items2), 1)
                self.assertEqual(items2[0]["quantity"], 5)

    def test_offline_threejs_vendored_and_precached(self):
        vendor_dir = APP_DIR / "static" / "vendor" / "three"
        three_js = vendor_dir / "three.min.js"
        orbit_js = vendor_dir / "OrbitControls.js"
        self.assertTrue(three_js.is_file() and three_js.stat().st_size > 100_000)
        self.assertTrue(orbit_js.is_file() and orbit_js.stat().st_size > 5_000)

        case3d = (APP_DIR / "static" / "js" / "modules" / "case3d.js").read_text(encoding="utf-8")
        self.assertIn("/static/vendor/three/", case3d)
        self.assertIn("three.min.js", case3d)
        self.assertIn("OrbitControls.js", case3d)

        sw = (APP_DIR / "static" / "sw.js").read_text(encoding="utf-8")
        self.assertIn("/static/vendor/three/three.min.js", sw)
        self.assertIn("/static/vendor/three/OrbitControls.js", sw)

    def test_gradebook_receipt_is_honest_about_local_recording(self):
        from modules.edu.integration import CanvasAdapter

        adapter = CanvasAdapter({"api_token": "tok"})
        ok, receipt = adapter.push_grade(
            {"id": "a1"},
            {"id": "s1", "student_id": "stu1", "status": "approved", "total_score": 18, "max_score": 20},
            confirmed=True,
        )
        self.assertTrue(ok)
        self.assertTrue(receipt["recorded_locally"])
        self.assertFalse(receipt["external_api_sent"])
        self.assertIn("enter grade", receipt["message"].lower())


if __name__ == "__main__":
    unittest.main()
