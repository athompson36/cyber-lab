"""Phase 4 regression tests: catalog dimensions, design_context AI injection, 3D/PCB exporters, and maker-site workflow."""
from __future__ import annotations

import io
import json
import os
import pathlib
import sqlite3
import struct
import sys
import tempfile
import unittest
import zipfile
from unittest import mock

import yaml

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
APP_DIR = REPO_ROOT / "inventory" / "app"
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


def _create_dim_inventory_db(db_path: str) -> None:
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
            specs TEXT
        )"""
    )
    conn.executemany(
        "INSERT INTO items (id, name, category, part_number, manufacturer, quantity, location, notes, specs) VALUES (?,?,?,?,?,?,?,?,?)",
        [
            (
                "lilygo_t_beam_1w",
                "LilyGO T-Beam 1W",
                "controller",
                "H756",
                "LilyGO",
                2,
                "Lab",
                "LoRa 1W",
                json.dumps({"length_mm": 100.0, "width_mm": 33.0, "height_mm": 18.0, "footprint": "LILYGO-TBEAM-1W", "mounting": "standoff"}),
            ),
            (
                "oled_sh1106",
                "SH1106 OLED 1.3in",
                "accessory",
                "OLED-13",
                "Generic",
                3,
                "Lab",
                "I2C display",
                json.dumps({"length_mm": 35.4, "width_mm": 33.5, "height_mm": 4.2, "footprint": "OLED-1.3-I2C", "mounting": "panel"}),
            ),
        ],
    )
    conn.commit()
    conn.close()


class TestPhase4DimensionsAndAiDesign(unittest.TestCase):
    """Verify Task 4.1: YAML catalog mechanical specs, design_context injection, and extended DESIGN parsing."""

    def test_catalog_yaml_contains_mechanical_dimensions(self):
        for fname in ("controllers.yaml", "sbcs.yaml"):
            data = yaml.safe_load((REPO_ROOT / "inventory" / "items" / fname).read_text(encoding="utf-8"))
            items = data.get("items") or []
            with_dims = [it for it in items if (it.get("specs") or {}).get("length_mm") and (it.get("specs") or {}).get("width_mm")]
            self.assertGreaterEqual(len(with_dims), 6, f"Expected >=6 dimensioned items in {fname}")

        self.assertTrue((REPO_ROOT / "docker" / "Dockerfile.cad-lab").is_file())
        self.assertTrue((REPO_ROOT / "docker" / "Dockerfile.kicad-lab").is_file())

    def test_extended_design_parser_and_prompt_injection(self):
        import config
        import project_ops
        from routes.projects import _build_project_ai_prompt, parse_design_from_ai_text

        sample_reply = (
            'Here is your enclosure and PCB layout.\n'
            'DESIGN: {"pin_outs": [{"pin": "GPIO8", "function": "I2C SDA", "notes": "OLED"}], '
            '"wiring": [{"from": "U1.GPIO8", "to": "U2.SDA", "net": "I2C_SDA"}], '
            '"schematic": "T-Beam 1W to OLED", '
            '"enclosure": "110x45x28mm box with USB-C and OLED cutouts.", '
            '"placements": [{"part_id": "lilygo_t_beam_1w", "name": "T-Beam 1W", "ref_des": "U1", "x_mm": 0, "y_mm": 0, "z_mm": 4, "length_mm": 100, "width_mm": 33, "height_mm": 18}], '
            '"enclosure_params": {"inner_length_mm": 110, "inner_width_mm": 45, "inner_height_mm": 28, "wall_mm": 2.4, "lid": true}, '
            '"pcb_outline": {"length_mm": 104, "width_mm": 40, "thickness_mm": 1.6, "layers": 2}}'
        )
        parsed = parse_design_from_ai_text(sample_reply)
        self.assertEqual(len(parsed["placements"]), 1)
        self.assertEqual(parsed["enclosure_params"]["inner_length_mm"], 110)
        self.assertEqual(parsed["pcb_outline"]["layers"], 2)

        with tempfile.TemporaryDirectory() as tmpdir:
            dc_dir = os.path.join(tmpdir, "design_context")
            prop_dir = os.path.join(tmpdir, "proposals")
            os.makedirs(dc_dir)
            os.makedirs(prop_dir)
            pathlib.Path(os.path.join(dc_dir, "lilygo_t_beam_1w.md")).write_text(
                "# LilyGO T-Beam 1W Mechanical\nBoard size: 100x33mm. Mounting holes M3.\n",
                encoding="utf-8",
            )
            db_path = os.path.join(tmpdir, "inventory.db")
            _create_dim_inventory_db(db_path)
            conn = sqlite3.connect(db_path)
            try:
                with (
                    mock.patch.object(config, "DESIGN_CONTEXT_DIR", dc_dir),
                    mock.patch.object(project_ops, "PROJECT_PROPOSALS_DIR", prop_dir),
                ):
                    pid = project_ops.save_proposal({
                        "title": "Field Repeater Case",
                        "controller": "esp32",
                        "parts_bom": [{"name": "LilyGO T-Beam 1W", "part_number": "H756", "quantity": 1}],
                    })
                    prompt = _build_project_ai_prompt(conn, pid, "Design a weatherproof enclosure")
                    self.assertIn("100.0x33.0x18.0mm", prompt)
                    self.assertIn("LILYGO-TBEAM-1W", prompt)
                    self.assertIn("design_context/lilygo_t_beam_1w.md", prompt)
                    self.assertIn("Mounting holes M3", prompt)
            finally:
                conn.close()


class TestPhase4CadPcbExportersAndMakerSites(unittest.TestCase):
    """Verify Tasks 4.2, 4.3, and 4.4: geometry API, STL/3MF/OBJ/STEP/SCAD, Gerber/KiCad/Netlist, and Maker Sites."""

    @classmethod
    def setUpClass(cls):
        import app as flask_app_mod
        cls.app = flask_app_mod.create_app({"TESTING": True})
        cls.client = cls.app.test_client()

    def test_geometry_cad_pcb_exporters_and_maker_sites_end_to_end(self):
        import config
        import project_ops

        with tempfile.TemporaryDirectory() as tmpdir:
            art_dir = os.path.join(tmpdir, "artifacts")
            prop_dir = os.path.join(art_dir, "project_proposals")
            os.makedirs(prop_dir)
            db_path = os.path.join(tmpdir, "inventory.db")
            _create_dim_inventory_db(db_path)

            with (
                mock.patch.object(config, "REPO_ROOT", tmpdir),
                mock.patch.object(config, "ARTIFACTS_DIR", art_dir),
                mock.patch.object(config, "get_database_path", return_value=db_path),
                mock.patch.object(project_ops, "PROJECT_PROPOSALS_DIR", prop_dir),
            ):
                # 1. Create a project with BOM, wiring, and enclosure notes
                r_create = self.client.post(
                    "/api/projects",
                    json={
                        "title": "MeshCore Field Node",
                        "description": "Portable T-Beam 1W node with OLED display",
                        "parts_bom": [
                            {"name": "LilyGO T-Beam 1W", "part_number": "H756", "quantity": 1},
                            {"name": "SH1106 OLED 1.3in", "part_number": "OLED-13", "quantity": 1},
                        ],
                        "pin_outs": [{"pin": "GPIO8", "function": "I2C SDA", "notes": "OLED"}],
                        "wiring": [
                            {"from": "U1.GPIO8", "to": "U2.SDA", "net": "I2C_SDA"},
                            {"from": "U1.GPIO9", "to": "U2.SCL", "net": "I2C_SCL"},
                        ],
                        "enclosure": "Compact 150x50x32mm box with USB-C, OLED display, and SMA LoRa antenna cutouts.",
                    },
                )
                self.assertEqual(r_create.status_code, 200)
                pid = r_create.get_json()["id"]

                # 2. Geometry resolution merges catalog dimensions & infers cutouts
                r_geom = self.client.get(f"/api/projects/{pid}/geometry")
                self.assertEqual(r_geom.status_code, 200)
                geom = r_geom.get_json()["geometry"]
                self.assertEqual(len(geom["placements"]), 2)
                self.assertEqual(geom["placements"][0]["length_mm"], 100.0)
                self.assertEqual(geom["enclosure_params"]["inner_length_mm"], 150.0)
                cutout_names = {c["name"] for c in geom["enclosure_params"]["cutouts"]}
                self.assertTrue({"USB-C", "Display", "SMA Antenna"}.issubset(cutout_names))

                # 3. Export Enclosure: scad, stl, obj, 3mf, step, md
                with self.client.get(f"/api/projects/{pid}/export/enclosure?format=scad") as r_scad:
                    self.assertEqual(r_scad.status_code, 200)
                    self.assertIn(b"module enclosure_body()", r_scad.data)

                with self.client.get(f"/api/projects/{pid}/export/enclosure?format=stl") as r_stl:
                    self.assertEqual(r_stl.status_code, 200)
                    stl_bytes = r_stl.data
                    self.assertGreater(len(stl_bytes), 84)
                    tri_count = struct.unpack("<I", stl_bytes[80:84])[0]
                    self.assertEqual(len(stl_bytes), 84 + tri_count * 50)
                    self.assertGreaterEqual(tri_count, 72)

                with self.client.get(f"/api/projects/{pid}/export/enclosure?format=obj") as r_obj:
                    self.assertEqual(r_obj.status_code, 200)
                    txt = r_obj.get_data(as_text=True)
                    self.assertIn("\nv ", txt)
                    self.assertIn("\nf ", txt)

                with self.client.get(f"/api/projects/{pid}/export/enclosure?format=3mf") as r_3mf:
                    self.assertEqual(r_3mf.status_code, 200)
                    with zipfile.ZipFile(io.BytesIO(r_3mf.data)) as zf:
                        names = set(zf.namelist())
                        self.assertTrue({"[Content_Types].xml", "_rels/.rels", "3D/3dmodel.model"}.issubset(names))
                        self.assertIn("<mesh>", zf.read("3D/3dmodel.model").decode("utf-8"))

                with self.client.get(f"/api/projects/{pid}/export/enclosure?format=step") as r_step:
                    self.assertEqual(r_step.status_code, 200)
                    step_txt = r_step.get_data(as_text=True)
                    self.assertTrue(step_txt.startswith("ISO-10303-21;"))
                    self.assertIn("END-ISO-10303-21;", step_txt)

                self.assertEqual(self.client.get(f"/api/projects/{pid}/export/enclosure?format=invalid").status_code, 400)

                # 4. Export PCB: netlist, kicad zip, gerber zip
                with self.client.get(f"/api/projects/{pid}/export/pcb?format=netlist") as r_net:
                    self.assertEqual(r_net.status_code, 200)
                    net_txt = r_net.get_data(as_text=True)
                    self.assertIn('(export (version "E")', net_txt)
                    self.assertIn("I2C_SDA", net_txt)

                with self.client.get(f"/api/projects/{pid}/export/pcb?format=kicad") as r_kicad:
                    self.assertEqual(r_kicad.status_code, 200)
                    with zipfile.ZipFile(io.BytesIO(r_kicad.data)) as zf:
                        exts = {pathlib.Path(n).suffix for n in zf.namelist()}
                        self.assertTrue({".kicad_pro", ".kicad_pcb", ".net"}.issubset(exts))

                with self.client.get(f"/api/projects/{pid}/export/pcb?format=gerber") as r_gerb:
                    self.assertEqual(r_gerb.status_code, 200)
                    with zipfile.ZipFile(io.BytesIO(r_gerb.data)) as zf:
                        names = zf.namelist()
                        self.assertTrue(any(n.endswith("-Edge_Cuts.gm1") for n in names))
                        self.assertTrue(any(n.endswith("-F_Cu.gtl") for n in names))
                        self.assertTrue(any(n.endswith("-PTH.drl") for n in names))
                        self.assertIn("manifest.json", names)

                self.assertEqual(self.client.get(f"/api/projects/{pid}/export/pcb?format=bad").status_code, 400)

                # 5. Maker Sites catalog, masked credentials, upload packaging, and external link CRUD
                r_sites = self.client.get("/api/maker-sites")
                self.assertEqual(r_sites.status_code, 200)
                site_ids = {s["id"] for s in r_sites.get_json()["sites"]}
                self.assertEqual(site_ids, {"jlcpcb", "pcbway", "oshpark", "printables", "thingiverse", "thangs"})

                r_cfg = self.client.post("/api/maker-sites/jlcpcb/config", json={"username": "fstech", "api_token": "secret-tok-123"})
                self.assertEqual(r_cfg.status_code, 200)
                self.assertTrue(r_cfg.get_json()["config"]["token_set"])
                self.assertNotIn("secret-tok-123", r_cfg.get_data(as_text=True))

                r_up_pcb = self.client.post(f"/api/projects/{pid}/upload-to", json={"site": "jlcpcb"})
                self.assertEqual(r_up_pcb.status_code, 200)
                up_pcb = r_up_pcb.get_json()
                self.assertTrue(up_pcb["success"])
                self.assertTrue(up_pcb["filename"].endswith(".zip"))
                self.assertTrue(up_pcb["token_configured"])

                r_up_3d = self.client.post(f"/api/projects/{pid}/upload-to?site=printables")
                self.assertEqual(r_up_3d.status_code, 200)
                self.assertTrue(r_up_3d.get_json()["filename"].endswith(".3mf"))

                # Reject unsafe URL scheme, accept https URL, list & delete
                r_bad_link = self.client.post(f"/api/projects/{pid}/maker-links", json={"site_id": "printables", "url": "javascript:alert(1)"})
                self.assertEqual(r_bad_link.status_code, 400)

                r_good_link = self.client.post(
                    f"/api/projects/{pid}/maker-links",
                    json={"site_id": "printables", "url": "https://www.printables.com/model/12345-meshcore-case", "revision": "v1.0"},
                )
                self.assertEqual(r_good_link.status_code, 201)
                link_id = r_good_link.get_json()["link"]["id"]

                r_links = self.client.get(f"/api/projects/{pid}/maker-links")
                self.assertGreaterEqual(len(r_links.get_json()["links"]), 3)

                r_del_link = self.client.delete(f"/api/projects/{pid}/maker-links/{link_id}")
                self.assertEqual(r_del_link.status_code, 200)


if __name__ == "__main__":
    unittest.main()
