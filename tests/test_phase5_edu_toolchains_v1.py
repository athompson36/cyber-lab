"""Phase 5 regression tests: EDU Teacher Module, GradebookAdapters, Rust/RF toolchains, /api/v1 & iOS/watchOS companion."""
from __future__ import annotations

import io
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


class TestPhase5ToolchainsAndSwiftCompanion(unittest.TestCase):
    """Verify Tasks 5.3 & 5.4: rust-embedded-lab, rf-lab, detect-toolchain.sh, and Swift companion package."""

    def test_specialized_toolchain_dockerfiles_and_detection(self):
        rust_df = (REPO_ROOT / "docker" / "Dockerfile.rust-embedded-lab").read_text(encoding="utf-8")
        self.assertIn("thumbv7em-none-eabihf", rust_df)
        self.assertIn("elf2uf2-rs", rust_df)

        rf_df = (REPO_ROOT / "docker" / "Dockerfile.rf-lab").read_text(encoding="utf-8")
        self.assertIn("rtl-sdr", rf_df)
        self.assertIn("gnuradio", rf_df)

        script = REPO_ROOT / "scripts" / "detect-toolchain.sh"
        if os.name != "nt":
            with tempfile.TemporaryDirectory() as tmpdir:
                root = pathlib.Path(tmpdir)
                for subdir, filename, expected in (
                    ("pio_proj", "platformio.ini", "platformio"),
                    ("idf_proj", "idf.py", "idf"),
                    ("rust_proj", "Cargo.toml", "cargo"),
                    ("flip_proj", "application.fam", "fbt"),
                    ("rf_proj", "rf_config.yaml", "rf"),
                    ("empty_proj", "README.md", "unknown"),
                ):
                    d = root / subdir
                    d.mkdir()
                    (d / filename).write_text("placeholder", encoding="utf-8")
                    proc = subprocess.run([str(script), str(d)], capture_output=True, text=True, timeout=10)
                    self.assertEqual(proc.returncode, 0)
                    self.assertEqual(proc.stdout.strip(), expected)

        from services import docker_ops
        with (
            mock.patch.object(docker_ops, "docker_available", return_value=(False, "off")),
        ):
            tools = {t["id"] for t in docker_ops.get_docker_tools()["tools"]}
            self.assertTrue({"rust-embedded-lab", "rf-lab", "platformio-lab", "esp-idf-lab"}.issubset(tools))

    def test_ios_watchos_swift_package_files_present(self):
        pkg = (REPO_ROOT / "clients" / "ios-watchos" / "Package.swift").read_text(encoding="utf-8")
        self.assertIn("CyberLabKit", pkg)
        self.assertIn(".watchOS(.v10)", pkg)
        swift_client = (REPO_ROOT / "clients" / "ios-watchos" / "Sources" / "CyberLabKit" / "CyberLabClient.swift").read_text(encoding="utf-8")
        self.assertIn("public actor CyberLabClient", swift_client)
        self.assertIn("/api/v1", swift_client)


class TestPhase5EduTeacherModule(unittest.TestCase):
    """Verify Tasks 5.1 & 5.2: EDU capture, pre-grade, compliant archive, review workflow, analytics, exports, and GradebookAdapter."""

    @classmethod
    def setUpClass(cls):
        import app as flask_app_mod
        cls.app = flask_app_mod.create_app({"TESTING": True})
        cls.client = cls.app.test_client()

    def test_edu_full_teacher_workflow_and_gradebook_guards(self):
        import config

        with tempfile.TemporaryDirectory() as tmpdir:
            art_dir = os.path.join(tmpdir, "artifacts")
            os.makedirs(art_dir)
            with (
                mock.patch.object(config, "ARTIFACTS_DIR", art_dir),
                mock.patch.dict(os.environ, {"CYBER_LAB_EDU_ROOT": ""}),
            ):
                # 1. Create assignment with rubric
                r_asgn = self.client.post(
                    "/api/edu/assignments",
                    json={
                        "title": "Ohms Law Quiz 1",
                        "subject": "Electronics",
                        "class_name": "Period 2",
                        "rubric": [
                            {"question_id": "Q1", "prompt": "State Ohm's law", "expected_answer": "V = I * R", "keywords": ["v", "i", "r", "ohm"], "max_points": 10, "topic": "ohms_law"},
                            {"question_id": "Q2", "prompt": "Unit of resistance", "expected_answer": "Ohm", "keywords": ["ohm"], "max_points": 10, "topic": "units"},
                        ],
                    },
                )
                self.assertEqual(r_asgn.status_code, 201)
                aid = r_asgn.get_json()["assignment"]["id"]

                # 2. Submit student 1 via multipart image upload + OCR text
                fake_jpg = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00\xff\xd9"
                r_sub1 = self.client.post(
                    f"/api/edu/assignments/{aid}/submissions",
                    data={
                        "student_id": "stu_01",
                        "student_name": "Ada Lovelace",
                        "manual_text": "Q1: V = I * R\nQ2: Ohm",
                        "file": (io.BytesIO(fake_jpg), "ada_quiz.jpg"),
                    },
                    content_type="multipart/form-data",
                )
                self.assertEqual(r_sub1.status_code, 201)
                sub1 = r_sub1.get_json()["submission"]
                self.assertEqual(sub1["status"], "pending")
                self.assertEqual(sub1["percentage"], 100.0)
                sid1 = sub1["id"]

                # Verify compliant archive: original.jpg, graded_overlay.png (valid PNG), grading.json
                with self.client.get(f"/api/edu/assignments/{aid}/submissions/{sid1}/files/original.jpg") as f_orig:
                    self.assertEqual(f_orig.status_code, 200)
                    self.assertTrue(f_orig.data.startswith(b"\xff\xd8"))
                with self.client.get(f"/api/edu/assignments/{aid}/submissions/{sid1}/files/graded_overlay.png") as f_ov:
                    self.assertEqual(f_ov.status_code, 200)
                    self.assertTrue(f_ov.data.startswith(b"\x89PNG"))
                with self.client.get(f"/api/edu/assignments/{aid}/submissions/{sid1}/files/grading.json") as f_gr:
                    self.assertEqual(f_gr.status_code, 200)
                    self.assertEqual(json.loads(f_gr.data)["student_id"], "stu_01")

                # 3. Submit student 2 with partial score
                r_sub2 = self.client.post(
                    f"/api/edu/assignments/{aid}/submissions",
                    json={"student_id": "stu_02", "student_name": "Grace Hopper", "manual_text": "Q1: voltage equals current times resistance\nQ2: volts"},
                )
                self.assertEqual(r_sub2.status_code, 201)
                sid2 = r_sub2.get_json()["submission"]["id"]

                # 4. Gradebook push MUST reject unconfirmed or unreviewed (pending) submissions
                r_push_unconf = self.client.post(
                    "/api/edu/gradebooks/google_classroom/push",
                    json={"assignment_id": aid, "submission_id": sid1, "confirmed": False},
                )
                self.assertEqual(r_push_unconf.status_code, 400)

                r_push_pending = self.client.post(
                    "/api/edu/gradebooks/google_classroom/push",
                    json={"assignment_id": aid, "submission_id": sid1, "confirmed": True},
                )
                self.assertEqual(r_push_pending.status_code, 400)

                # 5. Teacher approves sub1 and modifies sub2
                r_rev1 = self.client.post(
                    f"/api/edu/assignments/{aid}/submissions/{sid1}/review",
                    json={"status": "approved", "teacher_notes": "Great work"},
                )
                self.assertEqual(r_rev1.status_code, 200)
                self.assertEqual(r_rev1.get_json()["submission"]["status"], "approved")

                r_rev2 = self.client.post(
                    f"/api/edu/assignments/{aid}/submissions/{sid2}/review",
                    json={
                        "status": "approved",
                        "question_overrides": [{"question_id": "Q1", "points_awarded": 10.0, "feedback": "Full credit for verbal form"}],
                    },
                )
                self.assertEqual(r_rev2.status_code, 200)
                self.assertEqual(r_rev2.get_json()["submission"]["status"], "modified")
                self.assertEqual(r_rev2.get_json()["submission"]["total_score"], 10.0)

                # 6. Now confirmed push succeeds & gradebook providers/sync work
                r_gbs = self.client.get("/api/edu/gradebooks")
                gb_ids = {g["id"] for g in r_gbs.get_json()["providers"]}
                self.assertEqual(gb_ids, {"google_classroom", "canvas", "powerschool", "skyward"})

                r_cfg = self.client.post("/api/edu/gradebooks/canvas/config", json={"course_id": "PHYS-101", "api_token": "tok-secret"})
                self.assertEqual(r_cfg.status_code, 200)
                self.assertTrue(r_cfg.get_json()["config"]["token_set"])
                self.assertNotIn("tok-secret", r_cfg.get_data(as_text=True))

                r_sync = self.client.post("/api/edu/gradebooks/canvas/sync", json={"assignment_id": aid})
                self.assertEqual(r_sync.status_code, 200)
                self.assertEqual(r_sync.get_json()["sync"]["mode"], "live_ready")

                r_push_ok = self.client.post(
                    "/api/edu/gradebooks/canvas/push",
                    json={"assignment_id": aid, "submission_id": sid1, "confirmed": True},
                )
                self.assertEqual(r_push_ok.status_code, 200)
                self.assertEqual(r_push_ok.get_json()["receipt"]["score"], 20.0)

                # 7. Analytics & Exports (CSV, JSON, PDF)
                r_an = self.client.get(f"/api/edu/assignments/{aid}/analytics")
                self.assertEqual(r_an.status_code, 200)
                an = r_an.get_json()["analytics"]
                self.assertEqual(an["class_average_pct"], 75.0)
                self.assertEqual(an["most_missed_questions"][0]["question_id"], "Q2")

                r_stu = self.client.get("/api/edu/students/stu_02/analytics")
                self.assertEqual(r_stu.status_code, 200)
                stu = r_stu.get_json()["analytics"]
                self.assertTrue(any(s["topic"] == "ohms_law" for s in stu["strengths"]))
                self.assertTrue(any(w["topic"] == "units" for w in stu["weaknesses"]))

                with self.client.get(f"/api/edu/assignments/{aid}/export?format=csv") as f_csv:
                    self.assertEqual(f_csv.status_code, 200)
                    self.assertIn(b"Ada Lovelace", f_csv.data)
                with self.client.get(f"/api/edu/assignments/{aid}/export?format=json") as f_json:
                    self.assertEqual(f_json.status_code, 200)
                    self.assertEqual(json.loads(f_json.data)["analytics"]["submission_count"], 2)
                with self.client.get(f"/api/edu/assignments/{aid}/export?format=pdf") as f_pdf:
                    self.assertEqual(f_pdf.status_code, 200)
                    self.assertTrue(f_pdf.data.startswith(b"%PDF-1.4"))
                    self.assertIn(b"%%EOF", f_pdf.data)


class TestPhase5VersionedApiV1(unittest.TestCase):
    """Verify Task 5.4: /api/v1 endpoints, OpenAPI 3.1 contract, and companion voice/text chat."""

    @classmethod
    def setUpClass(cls):
        import app as flask_app_mod
        cls.app = flask_app_mod.create_app({"TESTING": True})
        cls.client = cls.app.test_client()

    def test_api_v1_endpoints_and_companion_chat(self):
        import config
        from services import fleet_store

        with tempfile.TemporaryDirectory() as tmpdir:
            art_dir = os.path.join(tmpdir, "artifacts")
            os.makedirs(art_dir)
            with (
                mock.patch.object(config, "ARTIFACTS_DIR", art_dir),
                mock.patch.object(fleet_store, "_initialized_targets", set()),
                mock.patch.dict(os.environ, {"DATABASE_URL": "", "REDIS_URL": "", "CYBER_LAB_EDU_ROOT": ""}),
            ):
                r_health = self.client.get("/api/v1/health")
                self.assertEqual(r_health.status_code, 200)
                h = r_health.get_json()
                self.assertEqual(h["api_version"], "1.0.0")
                self.assertTrue(h["capabilities"]["edu"])

                r_oa = self.client.get("/api/v1/openapi.json")
                self.assertEqual(r_oa.status_code, 200)
                oa = r_oa.get_json()
                self.assertEqual(oa["openapi"], "3.1.0")
                self.assertIn("/chat", oa["paths"])

                r_sum = self.client.get("/api/v1/summary")
                self.assertEqual(r_sum.status_code, 200)
                self.assertGreaterEqual(r_sum.get_json()["device_count"], 19)

                r_devs = self.client.get("/api/v1/devices")
                self.assertEqual(r_devs.status_code, 200)
                self.assertGreaterEqual(r_devs.get_json()["count"], 19)

                r_dev1 = self.client.get("/api/v1/devices/t_beam_1w")
                self.assertEqual(r_dev1.status_code, 200)

                r_inv = self.client.get("/api/v1/inventory?limit=5")
                self.assertEqual(r_inv.status_code, 200)

                r_chat = self.client.post(
                    "/api/v1/chat",
                    json={"message": "Computer, summarize this test", "mode": "voice", "source": "watchos"},
                )
                self.assertEqual(r_chat.status_code, 200)
                chat = r_chat.get_json()
                self.assertEqual(chat["intent"], "edu_summary")
                self.assertTrue(chat["spoken_reply"])

                self.assertEqual(self.client.get("/api/v1/fleet/status").status_code, 200)
                self.assertEqual(self.client.get("/api/v1/ota/channels").status_code, 200)


if __name__ == "__main__":
    unittest.main()
