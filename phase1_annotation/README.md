# Phase 1: ML Annotation & Model Training

## Overview
Instance segmentation pipeline: annotate satellite imagery → train YOLOv8-seg → evaluate on held-out test set.

**Imagery:** NAIP 0.6m/px (May 2022), SFO approach corridor
**Target:** mAP@0.5 ≥ 0.60

## Class Ontology

| ID | Class | Color | Description | Min instances |
|----|-------|-------|-------------|---------------|
| 0 | `aircraft` | Red (#FF6B6B) | Planes on taxiways, runways, aprons | 15 |
| 1 | `building` | Teal (#4ECDC4) | Industrial buildings, warehouses, terminals | 20 |
| 2 | `vehicle` | Yellow (#FFE66D) | Cars, trucks on roads and parking lots | 15 |

**Total target:** 50+ polygon annotations across all classes.

## Annotation Guidelines

### Quality Standards
- Polygon vertices must align with object edges — zero background bleed
- Each object gets its own independent polygon (no merged masks)
- Overlapping objects must have separate polygons
- Use 6-12 vertices for simple shapes (vehicles), 12-30 for complex (buildings)
- When in doubt, trace tighter rather than looser

### Per-Class Notes
- **Aircraft:** Trace the full silhouette including wings and tail. Include parked and taxiing aircraft.
- **Building:** Trace the rooftop footprint only (not shadows). Include HVAC units as part of the building if attached.
- **Vehicle:** Trace individual vehicles. Skip vehicles smaller than ~8px (too small for reliable detection at 0.6m/px).

## Pipeline

```
1. Download imagery     →  scripts/download_imagery.py
2. Extract ROI tiles    →  scripts/extract_roi.py
3. Curate tiles         →  scripts/curate_tiles.py
4. Annotate in LS       →  Label Studio (localhost:8080)
5. Export COCO JSON      →  Label Studio export
6. Convert to YOLO      →  scripts/coco_to_yolo.py
7. Prepare dataset      →  scripts/prepare_dataset.py
8. Train model          →  scripts/train.py
9. Evaluate             →  scripts/evaluate.py
```

## Quick Start

### Start Label Studio
```bash
label-studio start --port 8080
```

### After Annotation (export COCO JSON from Label Studio UI, then):
```bash
cd scripts/
python coco_to_yolo.py --coco ../data/annotations/instances.json --output ../data/labels/
python prepare_dataset.py --images ../data/tiles/annotate/ --labels ../data/labels/ --output ../data/dataset/
python train.py --data ../data/dataset/dataset.yaml --epochs 50
python evaluate.py --weights ../models/sfo_segmentation/weights/best.pt --data ../data/dataset/dataset.yaml --visualize --source ../data/dataset/images/test/
```

## Directory Structure
```
phase1_annotation/
├── data/
│   ├── raw/                    # Full GeoTIFF scenes (not in git)
│   ├── tiles/
│   │   ├── roi/                # All ROI-extracted tiles
│   │   └── annotate/           # Curated tiles for annotation (99 tiles)
│   ├── labels/                 # YOLO format labels (after conversion)
│   ├── annotations/            # COCO JSON exports from Label Studio
│   └── dataset/                # Final train/val/test split
├── models/                     # Trained weights
├── results/                    # Metrics, visualizations
├── scripts/                    # All pipeline scripts
├── label_studio_config.xml     # Label Studio project template
└── README.md
```
