#!/usr/bin/env python3
"""
Check upstream firmware status, local submodule commits, overlay patch compatibility,
and MeshCore upstream roadmap tracking (MC1-MC7).

Usage:
  python scripts/check-meshcore-upstream.py [--offline] [--json]
"""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import subprocess
import sys
import urllib.error
import urllib.request
from typing import Any

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent

MESHCORE_ROADMAP_ITEMS = [
    {"id": "MC1", "area": "Repeater/Bridge", "feature": "Standardise Transport Codes (zoning/filtering)", "status": "tracking"},
    {"id": "MC2", "area": "Core", "feature": "Round-trip manual path support", "status": "tracking"},
    {"id": "MC3", "area": "Companion + Apps", "feature": "Multiple sub-meshes, off-grid client repeat", "status": "tracking"},
    {"id": "MC4", "area": "Core + Apps", "feature": "LZW message compression", "status": "tracking"},
    {"id": "MC5", "area": "Core", "feature": "Dynamic CR for weak vs strong hops", "status": "tracking"},
    {"id": "MC6", "area": "Core", "feature": "Multiple virtual nodes on one device", "status": "tracking"},
    {"id": "MC7", "area": "Protocol V2", "feature": "Path hashes and new encryption (overlay impact check)", "status": "tracking"},
]

SUBMODULES = [
    {
        "id": "meshcore",
        "name": "MeshCore",
        "owner": "meshcore-dev",
        "repo": "MeshCore",
        "submodule_path": "devices/t_beam_1w/firmware/meshcore/repo",
        "patches_dir": "devices/t_beam_1w/firmware/meshcore/overlays",
    },
    {
        "id": "meshtastic",
        "name": "Meshtastic",
        "owner": "meshtastic",
        "repo": "firmware",
        "submodule_path": "devices/t_beam_1w/firmware/meshtastic/repo/firmware",
        "patches_dir": "devices/t_beam_1w/firmware/meshtastic/repo/patches",
    },
]


def _git(cwd: pathlib.Path, *args: str) -> tuple[int, str]:
    try:
        r = subprocess.run(["git", *args], cwd=str(cwd), capture_output=True, text=True, timeout=15)
        return r.returncode, (r.stdout or r.stderr or "").strip()
    except Exception as e:
        return 1, str(e)


def _fetch_latest_release(owner: str, repo: str) -> dict[str, Any]:
    url = f"https://api.github.com/repos/{owner}/{repo}/releases/latest"
    req = urllib.request.Request(url, headers={"Accept": "application/vnd.github.v3+json", "User-Agent": "cyber-lab-upstream-check/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=8) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        return {
            "tag": data.get("tag_name", ""),
            "published_at": data.get("published_at", ""),
            "url": data.get("html_url", ""),
            "error": None,
        }
    except (urllib.error.URLError, OSError, json.JSONDecodeError) as e:
        return {"tag": "", "published_at": "", "url": "", "error": str(e)[:160]}


def check_upstream_status(offline: bool = False) -> dict[str, Any]:
    """Inspect submodule commits, dirty state, overlay patch apply checks, and optional GitHub releases."""
    results: list[dict[str, Any]] = []
    all_patches_ok = True

    for item in SUBMODULES:
        sub_dir = REPO_ROOT / item["submodule_path"]
        patches_dir = REPO_ROOT / item["patches_dir"]
        entry: dict[str, Any] = {
            "id": item["id"],
            "name": item["name"],
            "upstream": f"{item['owner']}/{item['repo']}",
            "submodule_present": (sub_dir / ".git").exists(),
            "local_commit": "",
            "local_describe": "",
            "clean": False,
            "patches": [],
            "latest_release": None,
        }

        if entry["submodule_present"]:
            _, commit = _git(sub_dir, "rev-parse", "--short", "HEAD")
            _, desc = _git(sub_dir, "describe", "--tags", "--always")
            _, porcelain = _git(sub_dir, "status", "--porcelain")
            entry["local_commit"] = commit
            entry["local_describe"] = desc
            entry["clean"] = porcelain == ""

            if patches_dir.is_dir():
                for p in sorted(patches_dir.glob("*.patch")):
                    # Check either clean forward apply OR already applied cleanly
                    rc_fwd, err_fwd = _git(sub_dir, "apply", "--check", "-p1", str(p))
                    rc_rev = 1
                    if rc_fwd != 0:
                        rc_rev, _ = _git(sub_dir, "apply", "--reverse", "--check", "-p1", str(p))
                    ok = rc_fwd == 0 or rc_rev == 0
                    if not ok:
                        all_patches_ok = False
                    entry["patches"].append({
                        "file": p.name,
                        "compatible": ok,
                        "already_applied": rc_fwd != 0 and rc_rev == 0,
                        "error": None if ok else err_fwd[:200],
                    })

        if not offline:
            entry["latest_release"] = _fetch_latest_release(item["owner"], item["repo"])

        results.append(entry)

    return {
        "all_patches_compatible": all_patches_ok,
        "submodules": results,
        "meshcore_roadmap": MESHCORE_ROADMAP_ITEMS,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Check Cyber-Lab firmware upstream & overlay patch status.")
    parser.add_argument("--offline", action="store_true", help="Skip GitHub API requests; check local git & patches only.")
    parser.add_argument("--json", action="store_true", help="Output JSON.")
    args = parser.parse_args()

    report = check_upstream_status(offline=args.offline)
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        for s in report["submodules"]:
            state = "clean" if s["clean"] else "dirty"
            rel = (s.get("latest_release") or {}).get("tag") or ("offline" if args.offline else "n/a")
            print(f"[{s['name']}] local={s['local_describe']} ({s['local_commit']}, {state}) | latest={rel}")
            for p in s["patches"]:
                status = "OK (applied)" if p["already_applied"] else ("OK" if p["compatible"] else f"FAIL: {p['error']}")
                print(f"  - patch {p['file']}: {status}")
        print(f"\nMeshCore upstream roadmap items tracked: {len(report['meshcore_roadmap'])} (MC1-MC7)")
    return 0 if report["all_patches_compatible"] else 1


if __name__ == "__main__":
    sys.exit(main())
