"""Phase 0 & Phase 1 security, repo contract, and Flask Blueprint regression tests for Cyber-Lab."""
from __future__ import annotations

import json
import os
import pathlib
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


class TestRepoContractsAndConfigs(unittest.TestCase):
    """Verify repository structure, Dockerfile, scripts, registries, and CI configs."""

    def test_all_devices_meet_strict_contract(self):
        devices_dir = REPO_ROOT / "devices"
        self.assertTrue(devices_dir.is_dir())
        for child in sorted(devices_dir.iterdir()):
            if not child.is_dir() or child.name.startswith("."):
                continue
            for required in ("firmware", "configs", "pinmaps", "notes"):
                self.assertTrue(
                    (child / required).is_dir(),
                    f"{child.name} missing required directory '{required}'",
                )
            self.assertTrue(
                (child / "DEVICE_CONTEXT.md").is_file(),
                f"{child.name} missing DEVICE_CONTEXT.md",
            )

    def test_dockerfile_copies_blueprints_services_and_gunicorn(self):
        content = (APP_DIR / "Dockerfile").read_text(encoding="utf-8")
        for expected in ("datasheet_ops.py", "gunicorn.conf.py", "COPY routes/ routes/", "COPY services/ services/", "gunicorn"):
            self.assertIn(expected, content)

    def test_deploy_script_preserves_runtime_state(self):
        content = (REPO_ROOT / "scripts" / "deploy-cyber-lab-to-fs-dev.sh").read_text(encoding="utf-8")
        for excluded in ("--exclude 'artifacts'", "--exclude 'inventory/inventory.db'", "--exclude 'design_context'", "--exclude '.venv-inventory'"):
            self.assertIn(excluded, content)

    def test_ci_checkout_has_recursive_submodules(self):
        content = (REPO_ROOT / ".github" / "workflows" / "build-tbeam1w.yml").read_text(encoding="utf-8")
        self.assertIn("submodules: recursive", content)

    def test_registry_tbeam_and_meshcore_aligned(self):
        tbeam = json.loads((REPO_ROOT / "registry" / "devices" / "t_beam_1w.json").read_text(encoding="utf-8"))
        self.assertEqual(tbeam["capability"]["flash_size"], "16MB")
        self.assertEqual(tbeam["capability"]["flash_mode"], "qio")
        self.assertEqual(tbeam["capability"]["firmware_flash_modes"]["meshtastic"], "dio")

        mc = json.loads((REPO_ROOT / "registry" / "firmware" / "meshcore.json").read_text(encoding="utf-8"))
        self.assertIn("meshcore-dev/MeshCore", mc["upstream"]["repo"])
        self.assertTrue(mc["artifact_pattern"].endswith("firmware.factory.bin"))

    def test_build_config_meshtastic_env_matches_platformio(self):
        import config
        self.assertIn("t-beam-1w", config.BUILD_CONFIG["t_beam_1w"]["meshtastic"]["envs"])
        self.assertNotIn("tbeam-1w", config.BUILD_CONFIG["t_beam_1w"]["meshtastic"]["envs"])

    def test_modular_frontend_assets_present(self):
        js_modules = list((APP_DIR / "static" / "js" / "modules").glob("*.js"))
        css_partials = list((APP_DIR / "static" / "css" / "partials").glob("*.css"))
        self.assertGreaterEqual(len(js_modules), 10)
        self.assertGreaterEqual(len(css_partials), 4)
        base_html = (APP_DIR / "templates" / "base.html").read_text(encoding="utf-8")
        self.assertIn('type="module"', base_html)


class TestSecurityAndOpsHardening(unittest.TestCase):
    """Verify path traversal, SSRF, chip detection, vision geometry, and artifact immutability."""

    def test_project_ops_blocks_path_traversal(self):
        import project_ops
        self.assertIsNone(project_ops.load_proposal("../ai_settings"))
        self.assertIsNone(project_ops.load_proposal("../../etc/passwd"))
        self.assertFalse(project_ops.delete_proposal("../ai_settings"))

        with tempfile.TemporaryDirectory() as tmpdir:
            with mock.patch.object(project_ops, "PROJECT_PROPOSALS_DIR", tmpdir):
                pid = project_ops.save_proposal({"id": "../escape_attempt", "title": "Test"})
                self.assertNotIn("..", pid)
                self.assertNotIn("/", pid)
                saved = os.path.join(tmpdir, pid + ".json")
                self.assertTrue(os.path.isfile(saved))
                loaded = project_ops.load_proposal(pid)
                self.assertEqual(loaded["title"], "Test")
                self.assertTrue(project_ops.delete_proposal(pid))
                self.assertFalse(os.path.isfile(saved))

    def test_config_wizard_blocks_path_traversal(self):
        import config_wizard_ops
        self.assertIsNone(config_wizard_ops.get_config_presets_dir("../../etc", "meshtastic"))
        self.assertIsNone(config_wizard_ops.get_config_presets_dir("../artifacts", "meshtastic"))

    def test_device_ops_ssrf_blocks_local_and_private_ips(self):
        import device_ops
        for bad_url in (
            "file:///etc/passwd",
            "ftp://example.com/a.pdf",
            "http://localhost:5050/api/settings/ai",
            "http://127.0.0.1:5050/",
            "http://192.168.4.100:5050/",
            "http://169.254.169.254/latest/meta-data/",
            "http://10.0.0.1/secret",
        ):
            ok, msg = device_ops._validate_public_http_url(bad_url)
            self.assertFalse(ok, f"Expected SSRF block for {bad_url}, got ok=True ({msg})")

    def test_flash_ops_chip_normalization_and_firmware_flash_modes(self):
        import config
        import flash_ops

        self.assertEqual(flash_ops._chip_from_esptool_output("Chip is ESP32-C6 (QFN40)"), "esp32c6")
        self.assertEqual(flash_ops._chip_from_esptool_output("Chip is ESP32-C3 (revision 3)"), "esp32c3")
        self.assertEqual(flash_ops._chip_from_esptool_output("Chip is ESP32-S3 (QFN56)"), "esp32s3")

        dev = config.FLASH_DEVICES["t_beam_1w"]
        mesh_args = flash_ops._write_flash_args(dev, "artifacts/t_beam_1w/meshtastic/2026-02-23/firmware.factory.bin")
        self.assertIn("dio", mesh_args)
        mc_args = flash_ops._write_flash_args(dev, "artifacts/t_beam_1w/meshcore/2026-02-23/firmware.factory.bin")
        self.assertIn("qio", mc_args)

    def test_flash_ops_protects_immutable_firmware_artifacts(self):
        import flash_ops

        with tempfile.TemporaryDirectory() as tmpdir:
            art_dir = os.path.join(tmpdir, "artifacts")
            bkp_dir = os.path.join(art_dir, "backups")
            fw_dir = os.path.join(art_dir, "t_beam_1w", "meshcore", "2026-02-23")
            os.makedirs(bkp_dir)
            os.makedirs(fw_dir)
            bkp_file = os.path.join(bkp_dir, "backup_test.bin")
            fw_file = os.path.join(fw_dir, "firmware.factory.bin")
            pathlib.Path(bkp_file).write_bytes(b"\x00")
            pathlib.Path(fw_file).write_bytes(b"\x00")

            with (
                mock.patch.object(flash_ops, "REPO_ROOT", tmpdir),
                mock.patch.object(flash_ops, "ARTIFACTS_DIR", art_dir),
                mock.patch.object(flash_ops, "BACKUPS_DIR", bkp_dir),
            ):
                ok, err = flash_ops.delete_artifact_or_backup("artifacts/t_beam_1w/meshcore/2026-02-23/firmware.factory.bin")
                self.assertFalse(ok)
                self.assertIn("immutable", err.lower())
                self.assertTrue(os.path.isfile(fw_file))

                ok, err = flash_ops.delete_artifact_or_backup("artifacts/backups/backup_test.bin")
                self.assertTrue(ok, err)
                self.assertFalse(os.path.isfile(bkp_file))

                ok, _ = flash_ops.delete_artifact_or_backup("../outside.bin")
                self.assertFalse(ok)

    def test_vision_ops_quad_corner_ordering_rotated(self):
        try:
            import numpy as np
            import vision_ops
        except ImportError:
            self.skipTest("numpy/cv2 not installed in this Python interpreter")

        pts = np.array([[420, 380], [90, 310], [390, 70], [110, 60]], dtype=np.float32)
        ordered = vision_ops._order_quad_corners(pts)
        self.assertEqual(ordered[0].tolist(), [110.0, 60.0])
        self.assertEqual(ordered[1].tolist(), [390.0, 70.0])
        self.assertEqual(ordered[2].tolist(), [420.0, 380.0])
        self.assertEqual(ordered[3].tolist(), [90.0, 310.0])

    def test_debug_ops_does_not_probe_chip_when_disabled(self):
        import debug_ops
        with mock.patch.object(debug_ops, "detect_chip_on_port") as mock_probe:
            ctx = debug_ops.get_debug_context(probe_chip=False)
            self.assertIn("health_checks", ctx)
            mock_probe.assert_not_called()


class TestFlaskAppSecurityRoutes(unittest.TestCase):
    """Test Flask HTTP endpoints via create_app() factory and test_client."""

    @classmethod
    def setUpClass(cls):
        try:
            import app as flask_app_mod
        except ImportError as e:
            raise unittest.SkipTest(f"Flask app dependencies missing: {e}")
        cls.app = flask_app_mod.create_app({"TESTING": True})
        cls.client = cls.app.test_client()

    def test_blueprints_registered(self):
        expected = {
            "inventory", "settings", "docker", "workspace", "devices",
            "config_wizard", "maps", "debug", "flash", "fleet", "ota",
            "voice", "projection", "edu", "api_v1", "projects",
        }
        self.assertTrue(expected.issubset(set(self.app.blueprints.keys())))

    def test_ai_settings_blocks_base_url_exfiltration(self):
        import config
        with (
            mock.patch.object(config, "get_openai_api_key", return_value="sk-real-secret"),
            mock.patch.object(config, "get_openai_base_url", return_value=""),
            mock.patch.object(config, "save_ai_settings") as mock_save,
        ):
            resp = self.client.post(
                "/api/settings/ai",
                json={"base_url": "https://attacker.example/v1"},
            )
            self.assertEqual(resp.status_code, 400)
            mock_save.assert_not_called()

            resp2 = self.client.post(
                "/api/settings/ai",
                json={"base_url": "ftp://evil.example", "api_key": "sk-new"},
            )
            self.assertEqual(resp2.status_code, 400)
            mock_save.assert_not_called()

    def test_optional_api_token_auth_middleware(self):
        with mock.patch.dict(os.environ, {"CYBER_LAB_API_TOKEN": "super-secret-token"}):
            resp_get = self.client.get("/api/settings/ai")
            self.assertEqual(resp_get.status_code, 200)

            resp_no_auth = self.client.post("/api/projects", json={"title": "Blocked"})
            self.assertEqual(resp_no_auth.status_code, 401)

            resp_bad = self.client.post(
                "/api/projects",
                json={"title": "Blocked"},
                headers={"Authorization": "Bearer wrong"},
            )
            self.assertEqual(resp_bad.status_code, 401)

            resp_ok = self.client.post(
                "/api/projects",
                json={"title": ""},
                headers={"Authorization": "Bearer super-secret-token"},
            )
            self.assertEqual(resp_ok.status_code, 400)

    def test_docker_container_action_refuses_non_lab_container(self):
        from services import docker_ops
        with (
            mock.patch.object(docker_ops, "docker_available", return_value=(True, "27.0.0")),
            mock.patch.object(
                docker_ops,
                "docker_containers",
                return_value=[{"id": "abc123def456", "name": "cyber-lab-web", "image": "cyber-lab-web:latest", "state": "running", "status": "Up"}],
            ),
        ):
            resp = self.client.post("/api/docker/containers/postgres-prod/stop")
            self.assertEqual(resp.status_code, 403)
            self.assertIn("Refused", resp.get_json().get("error", ""))

    def test_flash_routes_reject_path_traversal(self):
        from routes import flash as flash_routes
        with mock.patch.object(flash_routes, "_release_port"):
            resp_restore = self.client.post(
                "/api/flash/restore",
                data={"port": "/dev/ttyUSB0", "device_id": "t_beam_1w", "path": "../../etc/passwd"},
            )
            self.assertEqual(resp_restore.status_code, 400)

            resp_flash = self.client.post(
                "/api/flash/flash",
                data={"port": "/dev/ttyUSB0", "device_id": "t_beam_1w", "path": "inventory/app/app.py"},
            )
            self.assertEqual(resp_flash.status_code, 400)

    def test_invalid_integer_params_return_400(self):
        self.assertEqual(self.client.get("/api/workspace/stream?device=abc").status_code, 400)
        self.assertEqual(self.client.get("/api/agent/device-search?q=esp32&max_results=abc").status_code, 400)
        self.assertEqual(self.client.post("/api/debug/serial/start", json={"port": "/dev/null", "baud": "nope"}).status_code, 400)

    def test_flash_devices_and_ports_endpoints(self):
        import config
        import flash_ops

        resp_dev = self.client.get("/api/flash/devices")
        self.assertEqual(resp_dev.status_code, 200)
        ids = {d["id"] for d in resp_dev.get_json().get("devices", [])}
        self.assertIn("t_beam_1w", ids)

        with (
            mock.patch.object(config, "REPO_ROOT", "/workspace"),
            mock.patch.object(flash_ops, "list_serial_ports", return_value=[{"port": "/dev/ttyUSB0", "description": "USB"}]),
        ):
            resp_ports = self.client.get("/api/flash/ports")
            self.assertEqual(resp_ports.status_code, 200)
            self.assertNotIn("in_container_no_usb", resp_ports.get_json())

    def test_project_crud_including_delete(self):
        import project_ops

        with tempfile.TemporaryDirectory() as tmpdir:
            with mock.patch.object(project_ops, "PROJECT_PROPOSALS_DIR", tmpdir):
                resp_create = self.client.post("/api/projects", json={"title": "Unit Test Project"})
                self.assertEqual(resp_create.status_code, 200)
                pid = resp_create.get_json()["id"]

                resp_get = self.client.get(f"/api/projects/{pid}")
                self.assertEqual(resp_get.status_code, 200)

                resp_del = self.client.delete(f"/api/projects/{pid}")
                self.assertEqual(resp_del.status_code, 200)

                resp_missing = self.client.get(f"/api/projects/{pid}")
                self.assertEqual(resp_missing.status_code, 404)


if __name__ == "__main__":
    unittest.main()
