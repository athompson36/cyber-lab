"""Unit tests for native Windows x64 runtime support, data dir seeding, and packaging contracts."""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
APP_DIR = REPO_ROOT / "inventory" / "app"
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


class TestWindowsNativeRuntimeSupport(unittest.TestCase):
    def test_windows_server_seed_user_data_populates_writable_dir(self):
        import windows_server

        with tempfile.TemporaryDirectory() as tmp:
            windows_server._seed_user_data(str(REPO_ROOT), tmp)
            items_dir = Path(tmp) / "inventory" / "items"
            self.assertTrue(items_dir.is_dir())
            yaml_files = list(items_dir.glob("*.yaml"))
            self.assertGreaterEqual(len(yaml_files), 4)
            for sub in (
                "artifacts/backups",
                "artifacts/project_proposals",
                "artifacts/device_logs",
                "artifacts/edu",
                "ota",
            ):
                self.assertTrue((Path(tmp) / sub).is_dir(), f"Missing seeded subdir: {sub}")

    def test_windows_server_pick_port_auto_assigns_free_port(self):
        import windows_server

        port = windows_server._pick_port("127.0.0.1", 0, auto_port=True)
        self.assertGreater(port, 0)
        self.assertLessEqual(port, 65535)

    def test_esptool_command_resolution_includes_embedded_python_module(self):
        import flash_ops

        cmds = flash_ops._esptool_commands()
        self.assertEqual(cmds[0], [sys.executable, "-m", "esptool"])
        self.assertIn(["esptool"], cmds)

    def test_windows_installer_sources_and_rust_host_present(self):
        required = [
            REPO_ROOT / "installers" / "README.md",
            REPO_ROOT / "installers" / "scripts" / "build-windows.sh",
            REPO_ROOT / "installers" / "scripts" / "generate-windows-branding.py",
            REPO_ROOT / "installers" / "windows" / "installer.nsi",
            REPO_ROOT / "installers" / "windows" / "LICENSE.txt",
            REPO_ROOT / "installers" / "windows" / "launcher" / "cyber-lab-server.cmd",
            REPO_ROOT / "installers" / "windows" / "launcher" / "cyber-lab-mcp.cmd",
            REPO_ROOT / "installers" / "windows" / "launcher-rs" / "Cargo.toml",
            REPO_ROOT / "installers" / "windows" / "launcher-rs" / "build.rs",
            REPO_ROOT / "installers" / "windows" / "launcher-rs" / "cyberlab.rc",
            REPO_ROOT / "installers" / "windows" / "launcher-rs" / "src" / "main.rs",
        ]
        for path in required:
            self.assertTrue(path.is_file(), f"Missing Windows packaging file: {path}")

        nsi = (REPO_ROOT / "installers" / "windows" / "installer.nsi").read_text(encoding="utf-8")
        self.assertIn("CyberLab.exe", nsi)
        self.assertIn("cyber-lab-server.cmd", nsi)
        self.assertIn("cyber-lab-mcp.cmd", nsi)
        self.assertIn("MUI2.nsh", nsi)


if __name__ == "__main__":
    unittest.main()
