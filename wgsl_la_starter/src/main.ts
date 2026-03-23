import './styles.css';
import type { TwinState } from './data/types';
import { TwinStateStream } from './data/realtime';
import { OrbitRenderer } from './engine/renderer';
import { buildTwinInstances, cameraViewProj } from './app/scene';

const canvas = document.querySelector<HTMLCanvasElement>('#orbit-canvas');
const statusEl = document.querySelector<HTMLParagraphElement>('#status');
const targetEl = document.querySelector<HTMLParagraphElement>('#target');
const robotEl = document.querySelector<HTMLParagraphElement>('#robot');

if (!canvas || !statusEl || !targetEl || !robotEl) {
  throw new Error('Expected HUD/canvas elements are missing in index.html');
}

const canvasEl = canvas;

let latestState: TwinState | null = null;

const stream = new TwinStateStream(
  (state) => {
    latestState = state;

    targetEl.textContent = `Target WGS84 lat=${state.targetWgs84.lat.toFixed(6)} lon=${state.targetWgs84.lon.toFixed(6)}`;
    robotEl.textContent =
      `Robot shoulder=${state.robot.shoulder.toFixed(2)} rad elbow=${state.robot.elbow.toFixed(2)} rad carrying=${state.robot.carryingBoxId ?? 'none'}`;
  },
  (status) => {
    statusEl.textContent = status;
  }
);

async function start(): Promise<void> {
  const renderer = await OrbitRenderer.create(canvasEl);
  stream.connect();

  const frame = (timeMs: number): void => {
    if (latestState) {
      const viewProj = cameraViewProj(canvasEl.width, canvasEl.height, timeMs / 1000);
      const instances = buildTwinInstances(latestState);
      renderer.render(instances, viewProj, [0.45, 1, 0.25]);
    }

    window.requestAnimationFrame(frame);
  };

  window.requestAnimationFrame(frame);

  window.addEventListener('beforeunload', () => {
    stream.disconnect();
    renderer.destroy();
  });
}

start().catch((error: unknown) => {
  const message = error instanceof Error ? error.message : 'Unknown startup error';
  statusEl.textContent = message;
});
