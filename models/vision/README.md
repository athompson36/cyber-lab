# Custom Lab Vision Models (`models/vision/`)

Drop custom-trained Ultralytics YOLOv8 segmentation weights (`*.pt`) into this directory and select them directly in **Workspace → Model** (or via `POST /api/workspace/settings`).

## Quick Start: Training a Custom Bench Model

1. Scaffold a YOLO-seg dataset directory under `artifacts/vision_dataset/` using the curated Cyber-Lab class taxonomy (`lab_classes.yaml`):
   ```bash
   python scripts/train-lab-yolo.py --init-dataset
   ```
2. Capture bench frames (from a connected camera or `fs-dev`) and label polygons with Roboflow / CVAT / Label Studio in YOLO segmentation format under `artifacts/vision_dataset/{images,labels}/{train,val}/`.
3. Train and export directly into `models/vision/cyberlab-bench-seg.pt`:
   ```bash
   python scripts/train-lab-yolo.py --train --epochs 60 --name cyberlab-bench-seg
   ```
4. Reload the **Workspace** tab (or call `GET /api/workspace/models`) and select `models/vision/cyberlab-bench-seg.pt`.

> Note: Large `.pt` weights are gitignored so custom models stay local to your workstation or `fs-dev` host (`artifacts/` and `models/vision/*.pt` are preserved across deploys).
