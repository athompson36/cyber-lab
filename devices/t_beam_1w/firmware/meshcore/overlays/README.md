# MeshCore Lab Overlays — LilyGO T-Beam 1W

Per [CONTEXT.md](../../../../../CONTEXT.md), upstream firmware submodules under `repo/` must never carry uncommitted direct edits. Lab customizations live here and are applied automatically by `scripts/lab-build.sh` or manually via `./apply_lab_patches.sh`.

## Contents

- `001-tbeam1w-qio-16mb-merge.patch` — Sets T-Beam 1W board config to `qio` / `16MB` flash, enforces `boot_app0.bin` injection at `0xe000` in `merge-bin.py`, fixes path quoting for spaces, and updates `create_webflasher_bins.sh` and `webflasher/README.md`.
- `merge_tbeam1w_explicit.sh` — Explicit `esptool merge_bin` helper (bootloader `0x0` + partitions `0x8000` + `boot_app0.bin` `0xe000` + firmware `0x10000`, `qio` / `80m` / `16MB`) used by `scripts/lab-build.sh` to produce `firmware.factory.bin`.
- `apply_lab_patches.sh` — Idempotently applies all `*.patch` files in this directory onto `../repo`.

## Usage

```bash
# Apply overlays to the MeshCore submodule
./devices/t_beam_1w/firmware/meshcore/overlays/apply_lab_patches.sh

# Revert submodule back to clean upstream HEAD
git -C devices/t_beam_1w/firmware/meshcore/repo checkout -- .
```
