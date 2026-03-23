from __future__ import annotations

import asyncio

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from sim import MuJoCoWarehouseSim

app = FastAPI(title='Project Orbit MuJoCo Bridge', version='0.1.0')
app.add_middleware(
  CORSMiddleware,
  allow_origins=['*'],
  allow_credentials=True,
  allow_methods=['*'],
  allow_headers=['*'],
)

sim = MuJoCoWarehouseSim()


@app.get('/health')
async def health() -> dict:
  return {'status': 'ok'}


@app.get('/state')
async def state() -> dict:
  return sim.step(1 / 30)


@app.websocket('/ws')
async def ws_stream(websocket: WebSocket) -> None:
  await websocket.accept()

  try:
    while True:
      payload = sim.step(1 / 30)
      await websocket.send_json(payload)
      await asyncio.sleep(1 / 30)
  except WebSocketDisconnect:
    return
