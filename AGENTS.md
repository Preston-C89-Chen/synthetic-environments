# Synthetic Approach — South Bay Digital Twin Pipeline

## Project Overview
Portfolio case study for Aechelon Technology demonstrating a full synthetic environment pipeline:
Raw satellite/LiDAR data → ML annotation & training → GIS vectorization → 3D rendering → Interactive React web app.

**Geographic target:** SFO final approach corridor, South San Francisco industrial coastline (~37.6°N, -122.38°W)

## Project Structure
```
synthetic-environments/
├── AGENTS.md
├── synth_prd.md                 # Product requirements document
├── phase1_annotation/           # ML annotation & model training
│   ├── data/
│   │   ├── raw/                 # Raw satellite imagery tiles
│   │   ├── tiles/               # Processed 512x512 tiles
│   │   └── annotations/         # COCO JSON + masks
│   ├── models/                  # Trained weights & configs
│   ├── results/                 # Inference outputs, metrics, plots
│   ├── scripts/                 # Training, eval, tiling scripts
│   └── README.md
├── phase2_vectorization/        # QGIS/LiDAR processing
├── phase3_rendering/            # Blender scenes & exports
└── phase4_frontend/             # React + R3F application
```

## Tech Stack
- **Python:** 3.9.7 (Anaconda)
- **ML:** Ultralytics YOLOv8 (8.1.10), PyTorch 2.2.2, OpenCV 4.6
- **GIS:** QGIS, PDAL (Phase 2)
- **3D:** Blender 4.x (Phase 3)
- **Frontend:** React 18, TypeScript, Vite, React Three Fiber, Tailwind CSS (Phase 4)
- **Deployment:** Vercel (Phase 4)

## Phase 1: ML Annotation & Training
- **Annotation tool:** Label Studio (localhost:8080)
- **Model:** YOLOv8n-seg (instance segmentation), fine-tuned from pretrained weights
- **Classes:** aircraft (0), building (1), vehicle (2)
- **Dataset:** 50+ polygon annotations, 70/15/15 train/val/test split
- **Export:** COCO JSON format
- **Target metric:** mAP@0.5 ≥ 0.60
- **Imagery:** NAIP 0.6m/px (2022), SFO corridor, EPSG:26910

## Conventions
- All geospatial data uses EPSG:4326 (WGS84) unless otherwise noted
- Image tiles are 512×512 pixels
- Annotation format: COCO JSON
- Model weights go in `phase1_annotation/models/`
- Raw data is NOT committed to git (add to .gitignore)
- Scripts should be self-contained with argparse CLI interfaces

## Commands
- Train model: `cd phase1_annotation && python scripts/train.py`
- Evaluate model: `cd phase1_annotation && python scripts/evaluate.py`
- Generate tiles: `cd phase1_annotation && python scripts/tile_imagery.py`
