# Project Orbit: `wgsl_la_starter`

Toy digital-twin starter for a South San Francisco warehouse.

- Frontend: Vite + TypeScript + WebGPU + WGSL (no WebGL)
- Backend: FastAPI + MuJoCo streaming robot + box state
- Spatial model: WGS84 target coordinates converted to local meters (east, north, up)

## What This Demonstrates

1. A custom instanced WebGPU pipeline that renders warehouse geometry, robot links, and boxes.
2. GPU-friendly scene updates (single storage buffer write per frame for instance data).
3. A real-time bridge where MuJoCo publishes robot motion and box logistics.
4. GIS-aware targeting: robot places boxes toward a moving WGS84 waypoint.

## Folder Layout

```txt
wgsl_la_starter/
├── backend/
│   ├── requirements.txt
│   ├── server.py
│   └── sim.py
├── src/
│   ├── app/scene.ts            # Scene graph assembly + camera matrix
│   ├── data/realtime.ts        # WebSocket stream + fallback synthetic stream
│   ├── data/types.ts
│   ├── engine/gpu-context.ts   # Adapter/device/context bootstrap
│   ├── engine/mesh.ts          # Cube mesh (shared for all instances)
│   ├── engine/renderer.ts      # WGSL pipeline + buffers + draw pass
│   ├── shaders/warehouse.wgsl
│   └── spatial/geo.ts          # WGS84 <-> local cartesian
├── index.html
├── package.json
└── README.md
```

## Run It

### 1) Backend (MuJoCo stream)

```bash
cd wgsl_la_starter/backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn server:app --reload --port 8000
```

Health check:

```bash
curl http://localhost:8000/health
```

### 2) Frontend (WebGPU renderer)

```bash
cd wgsl_la_starter
npm install
npm run dev
```

Open `http://localhost:5173` in a WebGPU-capable browser (Chrome/Edge current versions).

If backend is down, the frontend automatically switches to a synthetic local stream.

## Spatial Math Notes

- Local frame uses meters: `x=east`, `y=north`, `z=up`.
- WGS84 to local uses a fast equirectangular approximation around an anchor point:
  - `x = dLon * cos(lat0) * R`
  - `y = dLat * R`
- This is accurate enough for a warehouse / corridor-scale toy scene.

## Performance Notes

- Geometry is instanced cubes with per-instance `model + color` in a storage buffer.
- CPU updates one packed `Float32Array` then calls one `queue.writeBuffer` for instances per frame.
- Camera/light uniforms are updated once per frame via a compact uniform buffer.

## Suggested Next Iterations

1. Replace equirectangular with ENU from ECEF for higher geospatial fidelity.
2. Add frustum culling + chunked instance buffers for large warehouse lots.
3. Move IK solve to GPU compute for batched multi-robot simulation.
4. Add command queue abstraction for tasking (`pick`, `place`, `hold`, `handoff`).
