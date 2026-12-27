"""Phase 3 regression tests: VisionBroadcaster, inventory matching, persisted procedures, custom YOLO, voice copilot, and /projection homography."""
from __future__ import annotations

import json
import os
import pathlib
import sqlite3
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


def _create_test_inventory_db(db_path: str) -> None:
    conn = sqlite3.connect(db_path)
    conn.execute(
        """CREATE TABLE items (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            category TEXT NOT NULL,
            part_number TEXT,
            manufacturer TEXT,
            quantity INTEGER,
            location TEXT,
            notes TEXT,
            specs_json TEXT
        )"""
    )
    conn.executemany(
        "INSERT INTO items (id, name, category, part_number, manufacturer, quantity, location, notes, specs_json) VALUES (?,?,?,?,?,?,?,?,?)",
        [
            ("t-beam-1w", "LilyGO T-Beam 1W", "controller", "H756", "LilyGO", 2, "Bench A1", "ESP32-S3 SX1262 LoRa board", "{}"),
            ("crescent-wrench", "6in Adjustable Wrench", "accessory", "WR-6", "Generic", 1, "Tool Drawer", "Hand tool wrench", "{}"),
            ("usb-c-cable", "USB-C Data Cable", "accessory", "USBC-1M", "Anker", 5, "Cable Bin", "Flashing data cable", "{}"),
        ],
    )
    conn.commit()
    conn.close()


class TestPhase3VisionAndProcedures(unittest.TestCase):
    """Verify Tasks 3.1, 3.2, and 3.3: settings, custom models, inventory matching, and persisted procedures."""

    @classmethod
    def setUpClass(cls):
        import app as flask_app_mod
        cls.app = flask_app_mod.create_app({"TESTING": True})
        cls.client = cls.app.test_client()

    def test_dockerfile_prebakes_yolo_and_voice_service_exists(self):
        dockerfile = (APP_DIR / "Dockerfile").read_text(encoding="utf-8")
        self.assertIn("PREBAKE_YOLO", dockerfile)
        self.assertIn("yolov8n-seg.pt", dockerfile)

        compose = (REPO_ROOT / "docker" / "cyber-lab-compose.yml").read_text(encoding="utf-8")
        self.assertIn("voice-service:", compose)
        self.assertIn('profiles: ["voice"]', compose)

        self.assertTrue((REPO_ROOT / "services" / "voice-service" / "Dockerfile").is_file())
        self.assertTrue((REPO_ROOT / "services" / "voice-service" / "voice_daemon.py").is_file())
        self.assertTrue((REPO_ROOT / "models" / "vision" / "lab_classes.yaml").is_file())

    def test_workspace_settings_and_custom_model_discovery(self):
        import config
        import vision_ops

        with tempfile.TemporaryDirectory() as tmpdir:
            art_dir = os.path.join(tmpdir, "artifacts")
            models_dir = os.path.join(tmpdir, "models", "vision")
            os.makedirs(art_dir)
            os.makedirs(models_dir)
            custom_pt = os.path.join(models_dir, "cyberlab-bench-seg.pt")
            pathlib.Path(custom_pt).write_bytes(b"FAKE_PT_WEIGHTS")

            with (
                mock.patch.object(config, "REPO_ROOT", tmpdir),
                mock.patch.object(config, "ARTIFACTS_DIR", art_dir),
                mock.patch.object(vision_ops, "_yolo_model_name", "yolov8n-seg.pt"),
            ):
                # Model listing discovers custom .pt
                r_mod = self.client.get("/api/workspace/models")
                self.assertEqual(r_mod.status_code, 200)
                mod_ids = {m["id"] for m in r_mod.get_json()["models"]}
                self.assertIn("yolov8n-seg.pt", mod_ids)
                self.assertIn("models/vision/cyberlab-bench-seg.pt", mod_ids)

                # Save valid settings (rotation 90, custom model, confidence)
                r_set = self.client.post(
                    "/api/workspace/settings",
                    json={"rotation_deg": 90, "target_fps": 20, "confidence": 0.25, "model_path": "models/vision/cyberlab-bench-seg.pt"},
                )
                self.assertEqual(r_set.status_code, 200)
                st = r_set.get_json()["settings"]
                self.assertEqual(st["rotation_deg"], 90)
                self.assertEqual(st["target_fps"], 20)
                self.assertEqual(st["model_path"], "models/vision/cyberlab-bench-seg.pt")

                # Reject invalid rotation and path traversal in model_path
                self.assertEqual(self.client.post("/api/workspace/settings", json={"rotation_deg": 45}).status_code, 400)
                self.assertEqual(self.client.post("/api/workspace/settings", json={"model_path": "../../evil.pt"}).status_code, 400)

                # Status endpoint returns broadcaster + settings
                r_status = self.client.get("/api/workspace/status")
                self.assertEqual(r_status.status_code, 200)
                self.assertIn("broadcaster", r_status.get_json())

    def test_visual_inventory_matching_and_persisted_procedures(self):
        import config
        from services import workspace_state as ws

        with tempfile.TemporaryDirectory() as tmpdir:
            art_dir = os.path.join(tmpdir, "artifacts")
            os.makedirs(art_dir)
            db_path = os.path.join(tmpdir, "inventory.db")
            _create_test_inventory_db(db_path)

            with (
                mock.patch.object(config, "ARTIFACTS_DIR", art_dir),
                mock.patch.object(config, "get_database_path", return_value=db_path),
                mock.patch.dict(os.environ, {"REDIS_URL": ""}),
            ):
                # Visual detection matching + normalized bbox coordinates
                enriched = ws.set_latest_detections(
                    [
                        {"class": "circuit board", "confidence": 0.88, "bbox": [100, 120, 300, 240]},
                        {"class": "crescent wrench", "confidence": 0.72, "bbox": [400, 200, 560, 360]},
                    ],
                    frame_size=(640, 480),
                )
                self.assertEqual(len(enriched), 2)
                self.assertEqual(enriched[0]["bbox_norm"], [0.1562, 0.25, 0.4688, 0.5])
                self.assertTrue(any(m["id"] == "t-beam-1w" for m in enriched[0]["inventory_matches"]))
                self.assertTrue(any(m["id"] == "crescent-wrench" for m in enriched[1]["inventory_matches"]))

                r_det = self.client.get("/api/workspace/detections")
                self.assertEqual(r_det.status_code, 200)
                self.assertEqual(r_det.get_json()["frame_size"], [640, 480])

                # Persisted procedures CRUD + step tracking
                r_create = self.client.post(
                    "/api/workspace/procedures",
                    json={
                        "title": "Flash T-Beam 1W",
                        "steps": [
                            {"step_index": 1, "text": "Connect USB-C cable", "focus_keyword": "cable"},
                            {"step_index": 2, "text": "Hold BOOT and tap RESET", "focus_keyword": "board"},
                        ],
                    },
                )
                self.assertEqual(r_create.status_code, 201)
                proc_id = r_create.get_json()["procedure"]["id"]

                r_step = self.client.post("/api/workspace/procedure/step", json={"index": 1, "mark_completed": True})
                self.assertEqual(r_step.status_code, 200)
                self.assertEqual(r_step.get_json()["current_index"], 1)
                self.assertIn(0, r_step.get_json()["completed_steps"])

                r_list = self.client.get("/api/workspace/procedures")
                self.assertEqual(r_list.status_code, 200)
                self.assertEqual(r_list.get_json()["active_id"], proc_id)

                r_del = self.client.delete(f"/api/workspace/procedures/{proc_id}")
                self.assertEqual(r_del.status_code, 200)
                self.assertEqual(len(self.client.get("/api/workspace/procedures").get_json()["procedures"]), 0)

    def test_train_lab_yolo_init_and_validate_cli(self):
        script = REPO_ROOT / "scripts" / "train-lab-yolo.py"
        self.assertTrue(script.is_file())
        with tempfile.TemporaryDirectory() as tmpdir:
            ds_dir = pathlib.Path(tmpdir) / "ds"
            p_init = subprocess.run(
                [sys.executable, str(script), "--init-dataset", "--dataset-dir", str(ds_dir), "--json"],
                cwd=str(REPO_ROOT),
                capture_output=True,
                text=True,
                timeout=15,
            )
            self.assertEqual(p_init.returncode, 0, p_init.stderr)
            init_data = json.loads(p_init.stdout)
            self.assertTrue(init_data["ok"])
            self.assertEqual(init_data["class_count"], 16)
            self.assertTrue((ds_dir / "dataset.yaml").is_file())

            p_val = subprocess.run(
                [sys.executable, str(script), "--validate", "--dataset-dir", str(ds_dir), "--json"],
                cwd=str(REPO_ROOT),
                capture_output=True,
                text=True,
                timeout=15,
            )
            self.assertEqual(p_val.returncode, 1)  # empty dataset not yet ready for training
            val_data = json.loads(p_val.stdout)
            self.assertFalse(val_data["ready"])


class TestPhase3VoiceCopilotAndProjection(unittest.TestCase):
    """Verify Tasks 3.4 & 3.5: Voice intent router, homography solver, and /projection overlay."""

    @classmethod
    def setUpClass(cls):
        import app as flask_app_mod
        cls.app = flask_app_mod.create_app({"TESTING": True})
        cls.client = cls.app.test_client()

    def test_homography_solver_accuracy_and_collinear_rejection(self):
        from services import projection_service as proj

        src = [[0.1, 0.1], [0.9, 0.1], [0.9, 0.9], [0.1, 0.9]]
        dst = [[0.15, 0.2], [0.88, 0.12], [0.92, 0.85], [0.08, 0.91]]
        H = proj.compute_homography(src, dst)
        H_inv = proj.compute_homography(dst, src)
        self.assertIsNotNone(H)
        self.assertIsNotNone(H_inv)
        assert H is not None and H_inv is not None

        for (sx, sy), (dx, dy) in zip(src, dst):
            px, py = proj.transform_point(H, sx, sy)
            self.assertAlmostEqual(px, dx, places=4)
            self.assertAlmostEqual(py, dy, places=4)
            rx, ry = proj.transform_point(H_inv, px, py)
            self.assertAlmostEqual(rx, sx, places=4)
            self.assertAlmostEqual(ry, sy, places=4)

        # Degenerate collinear points must be rejected
        collinear = [[0.1, 0.1], [0.3, 0.1], [0.6, 0.1], [0.9, 0.1]]
        self.assertIsNone(proj.compute_homography(collinear, dst))

    def test_projection_routes_and_sse_stream(self):
        import config
        from services import workspace_state as ws

        with tempfile.TemporaryDirectory() as tmpdir:
            art_dir = os.path.join(tmpdir, "artifacts")
            os.makedirs(art_dir)
            with (
                mock.patch.object(config, "ARTIFACTS_DIR", art_dir),
                mock.patch.dict(os.environ, {"REDIS_URL": ""}),
            ):
                # Projection HTML page loads cleanly
                r_page = self.client.get("/projection")
                self.assertEqual(r_page.status_code, 200)
                self.assertIn(b"projection-svg", r_page.data)

                # Calibrate homography
                r_cal = self.client.post(
                    "/api/projection/calibrate",
                    json={
                        "camera_points": [[0.1, 0.1], [0.9, 0.1], [0.9, 0.9], [0.1, 0.9]],
                        "projector_points": [[0.2, 0.2], [0.8, 0.2], [0.8, 0.8], [0.2, 0.8]],
                        "projector_resolution": [1920, 1080],
                    },
                )
                self.assertEqual(r_cal.status_code, 200)
                self.assertTrue(r_cal.get_json()["calibration"]["calibrated"])

                # Populate detection & highlight keyword -> check projected transform
                ws.set_latest_detections(
                    [{"class": "wrench", "confidence": 0.9, "bbox": [320, 240, 448, 336]}],
                    frame_size=(640, 480),
                )
                self.client.post("/api/projection/highlight", json={"enabled": True, "highlight_keyword": "wrench", "theme": "amber"})

                r_state = self.client.get("/api/projection/state")
                self.assertEqual(r_state.status_code, 200)
                state = r_state.get_json()
                self.assertTrue(state["calibrated"])
                self.assertEqual(state["theme"], "amber")
                self.assertEqual(len(state["detections"]), 1)
                self.assertTrue(state["detections"][0]["highlighted"])

                # Camera-space annotation maps through homography cleanly
                r_ann = self.client.post(
                    "/api/projection/annotations",
                    json={"label": "GPIO 40 PA", "x": 0.5, "y": 0.5, "space": "camera"},
                )
                self.assertEqual(r_ann.status_code, 201)
                ann = r_ann.get_json()["annotation"]
                self.assertAlmostEqual(ann["x"], 0.5, places=3)
                self.assertAlmostEqual(ann["y"], 0.5, places=3)

                # SSE stream emits valid JSON event
                with self.client.get("/api/projection/stream?max_events=1") as r_sse:
                    self.assertEqual(r_sse.status_code, 200)
                    body = r_sse.get_data(as_text=True)
                    self.assertIn("data: ", body)
                    self.assertIn("GPIO 40 PA", body)

                # Clear annotations & reset
                self.assertEqual(self.client.delete(f"/api/projection/annotations?id={ann['id']}").status_code, 200)
                self.assertEqual(self.client.post("/api/projection/reset").status_code, 200)

    def test_voice_copilot_wake_word_and_intents(self):
        import config
        from services import fleet_store, workspace_state as ws

        with tempfile.TemporaryDirectory() as tmpdir:
            art_dir = os.path.join(tmpdir, "artifacts")
            os.makedirs(art_dir)
            db_path = os.path.join(tmpdir, "inventory.db")
            _create_test_inventory_db(db_path)

            with (
                mock.patch.object(config, "ARTIFACTS_DIR", art_dir),
                mock.patch.object(config, "REPO_ROOT", tmpdir),
                mock.patch.object(config, "get_database_path", return_value=db_path),
                mock.patch.object(fleet_store, "_initialized_targets", set()),
                mock.patch.dict(os.environ, {"DATABASE_URL": "", "REDIS_URL": ""}),
            ):
                ws.set_latest_detections(
                    [{"class": "circuit board", "confidence": 0.91, "bbox": [100, 100, 260, 220]}],
                    frame_size=(640, 480),
                )
                ws.save_procedure(
                    [
                        {"step_index": 1, "text": "Plug in USB-C", "focus_keyword": "cable"},
                        {"step_index": 2, "text": "Flash firmware.factory.bin", "focus_keyword": "board"},
                    ],
                    title="Flash Bench",
                )

                # Ignore when wake word required and absent
                r_ign = self.client.post("/api/voice/command", json={"transcript": "what do you see", "require_wake_word": True})
                self.assertEqual(r_ign.status_code, 200)
                self.assertTrue(r_ign.get_json()["ignored"])

                # Vision describe intent
                r_vis = self.client.post("/api/voice/command", json={"transcript": "Computer, what components do you see?", "require_wake_word": True})
                self.assertEqual(r_vis.status_code, 200)
                vis = r_vis.get_json()
                self.assertTrue(vis["wake_word_matched"])
                self.assertEqual(vis["intent"], "vision_describe")
                self.assertIn("circuit board", vis["spoken_reply"].lower())

                # Procedure next & prev intents
                r_next = self.client.post("/api/voice/command", json={"transcript": "Computer, next step"})
                self.assertEqual(r_next.get_json()["intent"], "procedure_next")
                self.assertIn("Step 2 of 2", r_next.get_json()["spoken_reply"])

                r_prev = self.client.post("/api/voice/command", json={"transcript": "Computer, previous step"})
                self.assertEqual(r_prev.get_json()["intent"], "procedure_prev")
                self.assertIn("step 1 of 2", r_prev.get_json()["spoken_reply"].lower())

                # Inventory lookup intent
                r_inv = self.client.post("/api/voice/command", json={"transcript": "Computer, find T-Beam"})
                self.assertEqual(r_inv.get_json()["intent"], "inventory_search")
                self.assertIn("T-Beam", r_inv.get_json()["spoken_reply"])

                # Projection highlight intent
                r_proj = self.client.post("/api/voice/command", json={"transcript": "Computer, highlight wrench"})
                self.assertEqual(r_proj.get_json()["intent"], "projection_control")
                self.assertEqual(r_proj.get_json()["data"]["highlight_keyword"], "wrench")

                # Fleet & OTA intents + status/config/history
                self.assertEqual(self.client.post("/api/voice/command", json={"transcript": "Computer, fleet status"}).get_json()["intent"], "fleet_status")
                self.assertEqual(self.client.post("/api/voice/command", json={"transcript": "Computer, ota status"}).get_json()["intent"], "ota_status")

                r_cfg = self.client.post("/api/voice/config", json={"mode": "text", "tts_enabled": False})
                self.assertEqual(r_cfg.status_code, 200)
                self.assertEqual(r_cfg.get_json()["config"]["mode"], "text")

                r_hist = self.client.get("/api/voice/history")
                self.assertEqual(r_hist.status_code, 200)
                self.assertGreaterEqual(len(r_hist.get_json()["history"]), 6)


if __name__ == "__main__":
    unittest.main()
