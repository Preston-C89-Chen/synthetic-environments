# Synthetic Approach: South Bay Digital Twin Pipeline

## 1. Project Overview

**Objective:** Design and build an interactive, end-to-end case study demonstrating the full pipeline for creating high-fidelity synthetic environments — from raw geospatial data to trained ML model to interactive 3D scene in the browser.

**Target Audience:** Technical Recruiters, Hiring Managers, and GIS/Simulation Engineers at Aechelon Technology and similar defense/aerospace contractors.

**Geographic Bounds:** The final approach corridor into SFO, focusing on the South San Francisco industrial coastline and bay waters (~37.6°N, -122.38°W).

**Timeline:** 2–3 weeks (aggressive). Every phase must be scoped to its minimum viable deliverable.

---

## 2. Core Themes & Value Proposition

| Theme | What it proves | How the audience sees it |
|---|---|---|
| **Precision over Scale** | Sub-pixel annotation accuracy in dense, high-interference environments | Polygon masks that snap perfectly to object edges — zero background bleed |
| **Procedural Logic** | Ability to turn unstructured data (pixels, point clouds) into structured, rules-based vector data | Clean vector layers with deterministic clutter generation |
| **ML Competency** | End-to-end model training, not just annotation | Inference results on held-out imagery with quantified performance |
| **Production Quality** | Systems-level thinking + visual communication | Premium dark-mode UI with interactive 3D, not a static PDF |

---

## 3. Data Architecture & Pipeline

```
Phase 1                    Phase 2                    Phase 3                    Phase 4
────────────────────       ────────────────────       ────────────────────       ────────────────────
Satellite Imagery          LiDAR Point Cloud          Vector Footprints          All Assets
(GeoTIFF, ~0.3m/px)       (.las/.laz)                (.geojson)                 (images, glTF, JSON)
        │                          │                          │                          │
        ▼                          ▼                          │                          ▼
CVAT / Label Studio        QGIS: Point Cloud → DSM           │                  React + R3F SPA
  (polygon annotation)     (GeoTIFF raster)                   │                  (Vite + TypeScript)
        │                          │                          │                          │
        ▼                          ▼                          ▼                          ▼
COCO JSON annotations     Vectorize footprints        Blender: Extrude +         Vercel deploy
        │                  (.geojson polygons)         texture + light                   │
        ▼                          │                          │                          ▼
Train YOLOv8-seg or        Procedural clutter          Export .glb scenes         Live URL
  Mask R-CNN (fine-tune)   ruleset (Python script)     + beauty renders
        │                          │                          │
        ▼                          ▼                          ▼
Model weights +            Layered QGIS project        2x atmospheric renders
inference on test split    (Buildings, Clutter, Veg)   + glTF scene for web
```

### Intermediate Artifacts & Formats

| Step | Input Format | Output Format | Tool |
|---|---|---|---|
| Annotation | GeoTIFF tiles (512×512 px) | COCO JSON + PNG masks | CVAT or Label Studio |
| Model training | COCO dataset (train/val/test split) | .pt weights + metrics JSON | Ultralytics YOLOv8 or Detectron2 |
| Inference | Held-out GeoTIFF tiles | Overlay PNGs + mAP scores | Same framework |
| DSM extraction | .las/.laz point cloud | GeoTIFF (DSM raster) | QGIS + PDAL |
| Footprint vectorization | GeoTIFF DSM | GeoJSON polygons | QGIS contour/polygonize |
| Clutter generation | GeoJSON footprints + ruleset params | GeoJSON (clutter points) | Python script |
| 3D scene build | GeoJSON footprints + clutter | .blend project | Blender + BlenderGIS |
| Web export | .blend scene | .glb (Draco-compressed, <15MB) | Blender glTF exporter |
| Beauty renders | .blend scene | .webp (2K resolution) | Blender Cycles |
| Frontend | All above assets | Deployed SPA | React + R3F + Vite |

---

## 4. Feature Specifications & Phases

### Phase 1: ML Annotation & Model Training (Days 1–5)

**Goal:** Demonstrate end-to-end ML competency — from precise annotation to trained model with quantified results.

**Data Source:** High-resolution optical satellite imagery of the SFO approach corridor (maritime/industrial overlap). Source from Copernicus, Maxar Open Data, or NAIP.

**Annotation Requirements:**
- **Tool:** CVAT (self-hosted or cloud) or Label Studio
- **Ontology (3 classes):**
  1. `commercial_vessel` — cargo ships, tankers, barges
  2. `port_infrastructure` — cranes, docks, loading equipment
  3. `aircraft` — planes on taxiways/runways/apron
- **Volume:** Minimum 50 polygon-annotated instances across all classes, with at least 10 per class
- **Quality standard:** Polygon vertices must align with hard object edges. Zero background bleed. Overlapping objects must have independent masks.
- **Export format:** COCO JSON with PNG segmentation masks

**Model Training Requirements:**
- **Framework:** Ultralytics YOLOv8-seg (instance segmentation) — fastest path to results
- **Split:** 70/15/15 train/val/test
- **Training:** Fine-tune from `yolov8n-seg.pt` pretrained weights. Minimum 50 epochs, early stopping on val mAP.
- **Deliverables:**
  - Trained weights (.pt)
  - Training curves (loss, mAP over epochs)
  - Inference visualizations on test set (overlay predictions on imagery)
  - Per-class mAP@0.5 and mAP@0.5:0.95 scores

**Acceptance Criteria:**
- mAP@0.5 ≥ 0.60 on test set (given small dataset, this is realistic)
- At least 3 visually compelling inference overlay images for the portfolio
- Clean annotation export that could be handed to another team for reuse

**Scope guard:** Do NOT spend more than 2 days on annotation. 50 instances is the target — quality over quantity. If mAP is low, that's fine for a portfolio piece as long as the pipeline is complete and the training curves show learning.

---

### Phase 2: Feature Extraction & Vectorization (Days 4–8)

**Goal:** Show proficiency in translating raw LiDAR data into clean, layered vector geometries with procedural logic.

**Data Source:** Free LiDAR point clouds and DEMs from [OpenTopography](https://opentopography.org/) for a specific South San Francisco urban block (~0.5 km² area).

**Requirements:**

1. **DSM Extraction**
   - Process .las/.laz point cloud in QGIS using PDAL tools
   - Generate a Digital Surface Model (DSM) as GeoTIFF raster
   - Also generate a Digital Terrain Model (DTM) for ground-level reference
   - Compute normalized DSM (nDSM = DSM - DTM) for building height isolation

2. **Building Footprint Vectorization**
   - Threshold nDSM to isolate structures (height > 2.5m)
   - Polygonize the raster mask into clean GeoJSON building footprints
   - Simplify polygon geometry (Douglas-Peucker, tolerance ~1m) to remove raster stairstepping
   - Attribute each polygon with: `height_m`, `area_sqm`, `centroid_lat`, `centroid_lon`

3. **Procedural Clutter Ruleset**
   - Write a Python script that takes building footprints GeoJSON as input
   - Rules:
     - Buildings with `area_sqm > 500`: assign 1–3 HVAC unit points on roof
     - Buildings with `height_m > 10`: assign rooftop antenna point
     - All buildings: assign a random rooftop vent count proportional to area
   - Output: GeoJSON point layer with `clutter_type` attribute

4. **Vegetation Extraction (stretch goal)**
   - Classify LiDAR returns for vegetation (ASPRS class 3/4/5)
   - Generate vegetation canopy polygons

**Acceptance Criteria:**
- QGIS project with ≥3 distinct, color-coded vector layers: `buildings` (blue), `clutter` (orange), `vegetation` (green)
- All layers derive from elevation data — no manual drawing
- Clutter ruleset is deterministic and reproducible (seeded RNG)
- Exported GeoJSON files are valid and parseable by Blender

**Note:** Phase 2 can overlap with Phase 1 (days 4–5). Start data download and QGIS setup while model trains.

---

### Phase 3: 3D Environment & Atmospheric Rendering (Days 7–12)

**Goal:** Prove understanding of how simulated environments require realistic lighting and weather states for sensor simulation and pilot training.

**Tools:** Blender 4.x + BlenderGIS addon

**Requirements:**

1. **Geometry**
   - Import GeoJSON building footprints via BlenderGIS
   - Extrude each footprint to its `height_m` attribute value
   - Place procedural clutter objects (low-poly HVAC boxes, antennas) at clutter point locations
   - Add a ground plane with terrain-mapped texture

2. **Materials & Textures**
   - Apply PBR materials: concrete/metal for commercial buildings, asphalt for ground
   - Use procedural Blender textures (noise, voronoi) — no need for photoscanned assets
   - Clutter objects get simple metallic/painted materials

3. **Atmospheric Scenarios (2 required)**

   | Scenario | Time | Sun Angle | Fog | Key Visual |
   |---|---|---|---|---|
   | **Twilight approach** | Civil twilight | 2–6° below horizon | None | Long shadows, warm/cool contrast, visible building silhouettes |
   | **Coastal fog** | Mid-morning | 20–30° elevation | Volumetric, 200m visibility | Diffused light, muted colors, IFR conditions |

4. **Web Export**
   - Export the scene as `.glb` (glTF binary) with Draco mesh compression
   - Target: < 15 MB total for web delivery
   - Bake lighting into vertex colors or lightmap textures for performant web rendering
   - Separate export: 2x beauty renders as .webp at 2560×1440

**Acceptance Criteria:**
- Beauty renders look like screenshots from a modern flight simulator (DCS World / X-Plane 12 quality tier)
- .glb file loads in Three.js/R3F without errors and renders at ≥30 FPS on a mid-range laptop
- Both atmospheric scenarios are distinctly different and convey real weather conditions

**Scope guard:** Do NOT model individual window panes, interior geometry, or photorealistic textures. Keep geometry low-poly. The atmosphere and lighting sell the scene, not polygon count.

---

### Phase 4: Interactive Presentation Layer (Days 10–17)

**Goal:** Build a premium web interface with interactive 3D that elevates the technical pipeline into a memorable portfolio experience.

**Tools:** React 18+, TypeScript, Vite, React Three Fiber, Tailwind CSS

**Tech Stack Detail:**

| Concern | Choice | Rationale |
|---|---|---|
| Framework | React 18 + TypeScript | Industry standard, demonstrates frontend competency |
| Build tool | Vite | Fast HMR, optimized production builds |
| 3D engine | React Three Fiber + Drei | Declarative Three.js, good ecosystem |
| Styling | Tailwind CSS | Utility-first, fast iteration, dark mode built-in |
| Animation | Framer Motion | Smooth section transitions, scroll-triggered reveals |
| Deployment | Vercel | Zero-config, edge CDN, preview deploys |

**Design System:**
- Dark mode primary (`#0a0a0f` background, `#e5e5e5` text)
- Accent color: electric blue (`#3b82f6`) or amber (`#f59e0b`) — pick one
- Monospace headings (JetBrains Mono or similar) for a technical/engineering feel
- System sans-serif body text (Inter or similar)
- Generous whitespace, full-bleed imagery sections

**Page Structure (Single-Page App):**

```
┌─────────────────────────────────────────┐
│  HERO                                    │
│  Project title + one-line description    │
│  Animated 3D scene or looping render     │
├─────────────────────────────────────────┤
│  PIPELINE OVERVIEW                       │
│  Horizontal stepper showing 4 phases     │
│  Click to scroll to each section         │
├─────────────────────────────────────────┤
│  SECTION 1: ML ANNOTATION                │
│  Before/After image comparison slider    │
│  (Raw satellite ↔ Polygon masks)         │
│  Model metrics sidebar (mAP, curves)     │
├─────────────────────────────────────────┤
│  SECTION 2: FEATURE EXTRACTION           │
│  Layer toggle component                  │
│  Tabs: Raw LiDAR → DSM → Vectors → 3D   │
├─────────────────────────────────────────┤
│  SECTION 3: 3D ENVIRONMENT               │
│  Interactive R3F viewer                   │
│  Orbit controls, toggle fog/twilight     │
│  Beauty render gallery                   │
├─────────────────────────────────────────┤
│  SECTION 4: METHODOLOGY                  │
│  Pipeline diagram (animated)             │
│  Tech stack badges                       │
│  Data architecture summary               │
├─────────────────────────────────────────┤
│  FOOTER                                  │
│  Contact / GitHub / Resume links         │
└─────────────────────────────────────────┘
```

**Key Components:**

1. **Image Comparison Slider** — Draggable divider between raw satellite and ML mask overlay. Must be touch-friendly and maintain aspect ratio.

2. **Layer Toggle** — Tabbed interface switching a single viewport between: Raw LiDAR point cloud render, Clean DSM heatmap, Vector overlay, 3D render. Crossfade transition (200ms) between states. Zero layout shift.

3. **Interactive 3D Viewer** — React Three Fiber canvas with:
   - OrbitControls (constrained: no below-ground rotation)
   - Toggle between twilight and fog atmospheric presets
   - Progressive loading with suspense fallback
   - Performance target: 60 FPS on M1 MacBook, 30 FPS on integrated GPU

4. **Pipeline Stepper** — Horizontal progress indicator linking to each section. Highlights current section on scroll (Intersection Observer).

**Acceptance Criteria:**
- Lighthouse performance score ≥ 90
- Largest Contentful Paint < 2.5s
- Zero layout shift during component state changes (CLS = 0)
- Fully responsive (mobile, tablet, desktop)
- 3D viewer gracefully degrades (static image fallback if WebGL unavailable)
- Deployed to a live URL on Vercel

---

## 5. Risk Register & Mitigations

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| LiDAR coverage gap for target area | Medium | High | Pre-check OpenTopography coverage before committing to specific block. Have 2–3 backup areas identified. |
| Low mAP due to small dataset | High | Low | Frame as "pipeline demonstration, not production model." Show training curves proving the model learned. |
| .glb file too large for web | Medium | Medium | Aggressive Draco compression, LOD reduction, target < 15MB. Strip unused vertex data. |
| 3D viewer performance on low-end devices | Medium | Medium | Implement static image fallback. Use `useDetectGPU` from Drei for adaptive quality. |
| Scope creep | High | High | Strict phase timelines. "Good enough" beats "perfect." Ship in 2 weeks, polish in week 3. |
| Satellite imagery licensing | Low | High | Use Copernicus (free, open license) or NAIP. Verify license allows derivative display. |

---

## 6. Schedule (2-Week Sprint)

```
Week 1
───────────────────────────────────────────────────
Mon    Tue    Wed    Thu    Fri    Sat    Sun
 │      │      │      │      │      │      │
 ├──────┴──────┤      │      │      │      │
 │  P1: Annotate      │      │      │      │
 │  (data download,   ├──────┴──────┤      │
 │   CVAT setup,      │  P1: Train  │      │
 │   50 annotations)  │  (fine-tune,│      │
 │                     │   eval)     │      │
 ├─────────────────────┤             │      │
 │  P2: QGIS setup    ├─────────────┴──────┤
 │  (parallel)         │  P2: Vectorize +   │
 │                     │  clutter script    │
 │                     │                    │

Week 2
───────────────────────────────────────────────────
Mon    Tue    Wed    Thu    Fri    Sat    Sun
 │      │      │      │      │      │      │
 ├──────┴──────┤      │      │      │      │
 │  P3: Blender       │      │      │      │
 │  (import, extrude, ├──────┤      │      │
 │   texture, light)  │ P3:  │      │      │
 │                     │ glb  │      │      │
 │                     │export│      │      │
 ├─────────────────────┴──────┴──────┤      │
 │  P4: React app build              │      │
 │  (scaffold, components, 3D viewer)├──────┤
 │                                    │Polish│
 │                                    │Deploy│
```

**Milestones:**
- **Day 3:** 50 annotations complete, model training started
- **Day 5:** Model evaluated, Phase 2 vectorization complete
- **Day 8:** Blender scene built with both atmospheric renders
- **Day 10:** .glb exported and loading in R3F dev environment
- **Day 12:** All React components functional
- **Day 14:** Deployed to Vercel, polish pass complete

---

## 7. Definition of Done

The project is complete when:
- [ ] Live URL is accessible and loads in < 3 seconds
- [ ] All 4 pipeline phases are represented with interactive components
- [ ] 3D viewer runs at ≥ 30 FPS with orbit controls
- [ ] Image comparison slider works on mobile and desktop
- [ ] Layer toggle switches between ≥ 3 states with no layout shift
- [ ] Model training metrics are displayed (mAP, training curves)
- [ ] Source code is on GitHub with a clean README
- [ ] Beauty renders are portfolio-quality (suitable for a case study thumbnail)
