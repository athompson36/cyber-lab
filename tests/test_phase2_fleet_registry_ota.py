"""Phase 2 regression tests: fs-dev USB override, Fleet DB store, unified Registry, Hardware Inspector, OTA channels, and upstream check."""
from __future__ import annotations

import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
APP_DIR = REPO_ROOT / "inventory" / "app"
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


class TestPhase2InfrastructureAndScripts(unittest.TestCase):
    """Verify Phase 2.1/2.2/2.5 scripts, Docker Compose, Dockerfile, and upstream checker."""

    def test_generate_fs_dev_override_dry_run(self):
        if os.name == "nt":
            self.skipTest("POSIX shell script generate-fs-dev-override.sh is Linux/macOS only")
        script = REPO_ROOT / "scripts" / "generate-fs-dev-override.sh"
        self.assertTrue(script.is_file())
        proc = subprocess.run(
            [str(script), "--dry-run", "--devices", "/dev/video0,/dev/ttyUSB0,/dev/ttyACM0"],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            timeout=15,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("/dev/video0:/dev/video0", proc.stdout)
        self.assertIn("/dev/ttyUSB0:/dev/ttyUSB0", proc.stdout)
        self.assertIn("/dev/ttyACM0:/dev/ttyACM0", proc.stdout)
        self.assertIn("group_add:", proc.stdout)

    def test_dockerfile_and_compose_have_phase2_tools_and_services(self):
        dockerfile = (APP_DIR / "Dockerfile").read_text(encoding="utf-8")
        self.assertIn("dfu-util", dockerfile)
        self.assertIn("openocd", dockerfile)

        compose = (REPO_ROOT / "docker" / "cyber-lab-compose.yml").read_text(encoding="utf-8")
        self.assertIn("postgres:16-alpine", compose)
        self.assertIn("redis:7-alpine", compose)
        self.assertIn("DATABASE_URL=", compose)
        self.assertIn("REDIS_URL=", compose)

        udev_rules = (REPO_ROOT / "docker" / "udev" / "99-cyber-lab.rules").read_text(encoding="utf-8")
        self.assertIn("SUBSYSTEM==\"tty\"", udev_rules)

    def test_meshcore_upstream_check_offline_json(self):
        script = REPO_ROOT / "scripts" / "check-meshcore-upstream.py"
        self.assertTrue(script.is_file())
        proc = subprocess.run(
            [sys.executable, str(script), "--offline", "--json"],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            timeout=30,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        data = json.loads(proc.stdout)
        self.assertTrue(data["all_patches_compatible"])
        self.assertEqual(len(data["meshcore_roadmap"]), 7)
        sub_ids = {s["id"] for s in data["submodules"]}
        self.assertEqual(sub_ids, {"meshcore", "meshtastic"})
        for sub in data["submodules"]:
            if sub["submodule_present"]:
                self.assertTrue(sub["clean"], f"Submodule {sub['id']} should remain clean")


class TestPhase2UnifiedRegistry(unittest.TestCase):
    """Verify Phase 2.3 unified device/firmware registry coverage and API."""

    @classmethod
    def setUpClass(cls):
        import app as flask_app_mod
        cls.app = flask_app_mod.create_app({"TESTING": True})
        cls.client = cls.app.test_client()

    def test_registry_validates_all_devices_and_firmware(self):
        from services import registry_service

        report = registry_service.validate_registry()
        self.assertTrue(report["valid"], f"Registry validation errors: {report['errors']}")
        self.assertEqual(report["errors"], [])
        self.assertGreaterEqual(report["summary"]["registry_devices"], 19)
        self.assertGreaterEqual(report["summary"]["registry_firmware"], 5)

        flash_devs = registry_service.get_unified_flash_devices()
        for expected in ("t_beam_1w", "t_deck_plus", "ht_mesh_pocket_10000", "lumari_watch", "t_deck"):
            self.assertIn(expected, flash_devs)
        self.assertEqual(flash_devs["t_beam_1w"]["firmware_flash_modes"]["meshtastic"], "dio")
        self.assertEqual(flash_devs["t_beam_1w"]["firmware_flash_modes"]["meshcore"], "qio")

    def test_registry_http_endpoints(self):
        r_devs = self.client.get("/api/registry/devices")
        self.assertEqual(r_devs.status_code, 200)
        self.assertGreaterEqual(r_devs.get_json()["count"], 19)

        r_one = self.client.get("/api/registry/devices/t_beam_1w")
        self.assertEqual(r_one.status_code, 200)
        self.assertEqual(r_one.get_json()["device"]["id"], "t_beam_1w")

        r_missing = self.client.get("/api/registry/devices/no_such_board")
        self.assertEqual(r_missing.status_code, 404)

        r_fw = self.client.get("/api/registry/firmware")
        self.assertEqual(r_fw.status_code, 200)
        fw_ids = {f["id"] for f in r_fw.get_json()["firmware"]}
        self.assertTrue({"meshcore", "meshtastic", "launcher", "lumari_watch"}.issubset(fw_ids))

        r_rf = self.client.get("/api/registry/rf-presets")
        self.assertEqual(r_rf.status_code, 200)
        self.assertGreaterEqual(r_rf.get_json()["count"], 1)

        r_val = self.client.get("/api/registry/validate")
        self.assertEqual(r_val.status_code, 200)
        self.assertTrue(r_val.get_json()["valid"])


class TestPhase2FleetStoreAndHardwareInspector(unittest.TestCase):
    """Verify Phase 2.2/2.4 Fleet SQLite store, auto flash audit, and Hardware Inspector."""

    @classmethod
    def setUpClass(cls):
        import app as flask_app_mod
        cls.app = flask_app_mod.create_app({"TESTING": True})
        cls.client = cls.app.test_client()

    def test_fleet_sync_inspect_and_flash_history_end_to_end(self):
        import config
        import flash_ops
        from routes import flash as flash_routes
        from services import fleet_store

        with tempfile.TemporaryDirectory() as tmpdir:
            art_dir = os.path.join(tmpdir, "artifacts")
            fw_dir = os.path.join(art_dir, "t_beam_1w", "meshcore", "2026-02-23")
            os.makedirs(fw_dir)
            fw_bin = os.path.join(fw_dir, "firmware.factory.bin")
            pathlib.Path(fw_bin).write_bytes(b"\xe9\x00\x00\x00test-binary")

            with (
                mock.patch.dict(os.environ, {"DATABASE_URL": "", "REDIS_URL": ""}),
                mock.patch.object(config, "ARTIFACTS_DIR", art_dir),
                mock.patch.object(fleet_store, "_initialized_targets", set()),
            ):
                # 1. Sync registry into isolated fleet DB
                r_sync = self.client.post("/api/fleet/sync-registry")
                self.assertEqual(r_sync.status_code, 200)
                self.assertTrue(r_sync.get_json()["success"])
                self.assertGreaterEqual(r_sync.get_json()["synced"]["devices"], 19)

                # 2. Fleet status reports sqlite backend and synced counts
                r_status = self.client.get("/api/fleet/status")
                self.assertEqual(r_status.status_code, 200)
                st = r_status.get_json()
                self.assertEqual(st["backend"], "sqlite")
                self.assertTrue(st["db_ok"])
                self.assertGreaterEqual(st["counts"]["devices"], 19)

                # 3. Hardware Inspector probes board and saves snapshot
                fake_probe = {
                    "ok": True,
                    "port": "/dev/ttyUSB0",
                    "chip": "esp32s3",
                    "chip_raw": "ESP32-S3 (QFN56) (revision v0.2)",
                    "crystal": "40MHz",
                    "features": "WiFi, BLE",
                    "mac": "aa:bb:cc:dd:ee:ff",
                    "flash_size": "16MB",
                    "flash_manufacturer": "c8",
                    "flash_device": "4018",
                    "suggested_device_ids": ["t_beam_1w"],
                    "raw_output": "Chip is ESP32-S3",
                    "error": None,
                }
                with mock.patch.object(flash_ops, "inspect_connected_device", return_value=fake_probe):
                    r_ins = self.client.post("/api/fleet/inspect", json={"port": "/dev/ttyUSB0"})
                self.assertEqual(r_ins.status_code, 200)
                ins_data = r_ins.get_json()
                self.assertTrue(ins_data["ok"])
                self.assertEqual(ins_data["snapshot"]["serial_or_uid"], "aa:bb:cc:dd:ee:ff")
                self.assertEqual(ins_data["snapshot"]["device_id"], "t_beam_1w")

                r_snaps = self.client.get("/api/fleet/snapshots?device_id=t_beam_1w")
                self.assertEqual(r_snaps.status_code, 200)
                self.assertEqual(r_snaps.get_json()["count"], 1)

                # 4. Flashing automatically records an entry in flash_history
                with (
                    mock.patch.object(config, "REPO_ROOT", tmpdir),
                    mock.patch.object(flash_routes, "_release_port"),
                    mock.patch.object(flash_ops, "flash_firmware", return_value=(True, "Flashed cleanly")),
                ):
                    r_flash = self.client.post(
                        "/api/flash/flash",
                        data={
                            "port": "/dev/ttyUSB0",
                            "device_id": "t_beam_1w",
                            "path": "artifacts/t_beam_1w/meshcore/2026-02-23/firmware.factory.bin",
                        },
                    )
                self.assertEqual(r_flash.status_code, 200)
                self.assertTrue(r_flash.get_json()["success"])

                r_hist = self.client.get("/api/fleet/flash-history?device_id=t_beam_1w")
                self.assertEqual(r_hist.status_code, 200)
                hist = r_hist.get_json()["history"]
                self.assertEqual(len(hist), 1)
                self.assertEqual(hist[0]["firmware_id"], "meshcore")
                self.assertTrue(hist[0]["success"])

                # 5. Map build tracking works
                r_map = self.client.post(
                    "/api/fleet/map-builds",
                    json={"region_slug": "us-midwest", "zoom_min": 8, "zoom_max": 12, "tile_count": 4200, "estimated_gb": 0.12, "sd_valid": True},
                )
                self.assertEqual(r_map.status_code, 201)
                r_map_list = self.client.get("/api/fleet/map-builds")
                self.assertEqual(r_map_list.status_code, 200)
                self.assertEqual(r_map_list.get_json()["count"], 1)


class TestPhase2OTAChannelsAndRollback(unittest.TestCase):
    """Verify Phase 2.5 OTA staging, SHA-256 verification, promotion, and non-destructive rollback."""

    @classmethod
    def setUpClass(cls):
        import app as flask_app_mod
        cls.app = flask_app_mod.create_app({"TESTING": True})
        cls.client = cls.app.test_client()

    def test_ota_stage_promote_rollback_and_tamper_detection(self):
        import config

        with tempfile.TemporaryDirectory() as tmpdir:
            art_dir = os.path.join(tmpdir, "artifacts")
            fw_dir_v1 = os.path.join(art_dir, "t_beam_1w", "meshcore", "v1")
            fw_dir_v2 = os.path.join(art_dir, "t_beam_1w", "meshcore", "v2")
            os.makedirs(fw_dir_v1)
            os.makedirs(fw_dir_v2)
            pathlib.Path(os.path.join(fw_dir_v1, "firmware.factory.bin")).write_bytes(b"MESHCORE_V1_BIN")
            pathlib.Path(os.path.join(fw_dir_v2, "firmware.factory.bin")).write_bytes(b"MESHCORE_V2_BIN")

            with (
                mock.patch.object(config, "REPO_ROOT", tmpdir),
                mock.patch.object(config, "ARTIFACTS_DIR", art_dir),
            ):
                # Stage v1 -> beta
                r1 = self.client.post(
                    "/api/ota/stage",
                    json={
                        "device_id": "t_beam_1w",
                        "firmware_id": "meshcore",
                        "path": "artifacts/t_beam_1w/meshcore/v1/firmware.factory.bin",
                        "channel": "beta",
                        "version": "1.12.0-rc1",
                        "notes": "Initial beta",
                    },
                )
                self.assertEqual(r1.status_code, 201)
                m1 = r1.get_json()["manifest"]
                self.assertEqual(len(m1["sha256"]), 64)

                # Promote v1 beta -> stable
                rp1 = self.client.post(
                    "/api/ota/promote",
                    json={"device_id": "t_beam_1w", "firmware_id": "meshcore"},
                )
                self.assertEqual(rp1.status_code, 200)
                self.assertEqual(rp1.get_json()["manifest"]["version"], "1.12.0-rc1")

                # Stage v2 -> beta and promote v2 -> stable
                r2 = self.client.post(
                    "/api/ota/stage",
                    json={
                        "device_id": "t_beam_1w",
                        "firmware_id": "meshcore",
                        "path": "artifacts/t_beam_1w/meshcore/v2/firmware.factory.bin",
                        "channel": "beta",
                        "version": "1.12.1",
                    },
                )
                self.assertEqual(r2.status_code, 201)
                rp2 = self.client.post(
                    "/api/ota/promote",
                    json={"device_id": "t_beam_1w", "firmware_id": "meshcore"},
                )
                self.assertEqual(rp2.status_code, 200)
                self.assertEqual(rp2.get_json()["manifest"]["previous_version"], "1.12.0-rc1")

                # Rollback stable -> returns 1.12.0-rc1 without deleting v2 binary
                rrb = self.client.post(
                    "/api/ota/rollback",
                    json={"device_id": "t_beam_1w", "firmware_id": "meshcore", "channel": "stable"},
                )
                self.assertEqual(rrb.status_code, 200)
                rb_manifest = rrb.get_json()["manifest"]
                self.assertEqual(rb_manifest["version"], "1.12.0-rc1")
                self.assertEqual(rb_manifest["rolled_back_from"], "1.12.1")
                v2_stable_bin = os.path.join(tmpdir, "ota", "stable", "t_beam_1w", "meshcore", "1.12.1", "firmware.factory.bin")
                self.assertTrue(os.path.isfile(v2_stable_bin), "Rollback must not delete previous binaries")

                # Tamper with beta binary -> promotion must refuse on SHA-256 mismatch
                beta_v2_bin = os.path.join(tmpdir, "ota", "beta", "t_beam_1w", "meshcore", "1.12.1", "firmware.factory.bin")
                pathlib.Path(beta_v2_bin).write_bytes(b"CORRUPTED_DATA")
                r_bad = self.client.post(
                    "/api/ota/promote",
                    json={"device_id": "t_beam_1w", "firmware_id": "meshcore"},
                )
                self.assertEqual(r_bad.status_code, 400)
                self.assertIn("checksum mismatch", r_bad.get_json()["error"].lower())

                # Verify path traversal is refused on stage
                r_trav = self.client.post(
                    "/api/ota/stage",
                    json={"device_id": "t_beam_1w", "firmware_id": "meshcore", "path": "../../etc/passwd.bin"},
                )
                self.assertEqual(r_trav.status_code, 400)

    def test_ota_upstream_status_endpoint_offline(self):
        resp = self.client.get("/api/ota/upstream-status?offline=1")
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertTrue(data["all_patches_compatible"])
        self.assertEqual(len(data["meshcore_roadmap"]), 7)


if __name__ == "__main__":
    unittest.main()
