"""Tests for asynchronous containerized build jobs, SSE log streaming, and flash API routes."""
from __future__ import annotations

import json
import pathlib
import sys
import time
import unittest
from unittest import mock

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
APP_DIR = REPO_ROOT / "inventory" / "app"
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))


class TestBuildJobsAndFlashRoutes(unittest.TestCase):
    """Verify async build job lifecycle, SSE streaming, and flash config routes."""

    @classmethod
    def setUpClass(cls):
        import app as flask_app_mod
        cls.app = flask_app_mod.create_app({"TESTING": True})
        cls.client = cls.app.test_client()

    def test_async_build_job_start_poll_and_sse_stream(self):
        from services import build_jobs

        def fake_stream(job, timeout=600):
            job.append_log("Building firmware in platformio-lab...")
            time.sleep(0.02)
            job.append_log("Merged firmware.factory.bin")
            return True, "artifacts/t_beam_1w/meshcore/ci/firmware.factory.bin"

        with mock.patch.object(build_jobs, "_run_container_build_streaming", side_effect=fake_stream):
            resp = self.client.post(
                "/api/flash/build/start",
                json={
                    "device_id": "t_beam_1w",
                    "firmware_id": "meshcore",
                    "env_name": "T_Beam_1W_SX1262_repeater",
                },
            )
            self.assertEqual(resp.status_code, 202)
            job_id = resp.get_json()["job"]["job_id"]

            # Stream SSE events to completion
            stream_resp = self.client.get(f"/api/flash/build/jobs/{job_id}/stream")
            self.assertEqual(stream_resp.status_code, 200)
            self.assertIn("text/event-stream", stream_resp.mimetype)

            events = []
            for raw_line in stream_resp.get_data(as_text=True).splitlines():
                if raw_line.startswith("data: "):
                    events.append(json.loads(raw_line[6:]))

            logs = [e["log"] for e in events if "log" in e]
            self.assertTrue(any("platformio-lab" in ln for ln in logs))
            done_events = [e for e in events if e.get("done")]
            self.assertEqual(len(done_events), 1)
            self.assertEqual(done_events[0]["job"]["status"], "succeeded")
            self.assertTrue(done_events[0]["job"]["artifact_path"].endswith("firmware.factory.bin"))

            # Detail & list endpoints reflect completed job
            detail = self.client.get(f"/api/flash/build/jobs/{job_id}")
            self.assertEqual(detail.status_code, 200)
            self.assertEqual(detail.get_json()["job"]["status"], "succeeded")

            jobs_list = self.client.get("/api/flash/build/jobs")
            self.assertEqual(jobs_list.status_code, 200)
            self.assertTrue(any(j["job_id"] == job_id for j in jobs_list.get_json()["jobs"]))

    def test_build_job_rejects_unknown_target_and_missing_job(self):
        resp_bad = self.client.post(
            "/api/flash/build/start",
            json={"device_id": "unknown_board", "firmware_id": "none"},
        )
        self.assertEqual(resp_bad.status_code, 400)
        self.assertEqual(self.client.get("/api/flash/build/jobs/nonexistent").status_code, 404)
        self.assertEqual(self.client.get("/api/flash/build/jobs/nonexistent/stream").status_code, 404)

    def test_flash_build_config_and_patches_routes(self):
        resp_cfg = self.client.get("/api/flash/build-config")
        self.assertEqual(resp_cfg.status_code, 200)
        builds = resp_cfg.get_json()["builds"]
        meshtastic = [b for b in builds if b["device_id"] == "t_beam_1w" and b["firmware_id"] == "meshtastic"]
        self.assertEqual(len(meshtastic), 1)
        self.assertIn("t-beam-1w", meshtastic[0]["envs"])

        resp_patches = self.client.get("/api/flash/patches?device_id=t_beam_1w&firmware_id=meshtastic")
        self.assertEqual(resp_patches.status_code, 200)
        names = [p["name"] for p in resp_patches.get_json()["patches"]]
        self.assertIn("002-tbeam1w-variant-guard.patch", names)


if __name__ == "__main__":
    unittest.main()
