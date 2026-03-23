import type { TwinState } from './types';
import { localToWgs84 } from '../spatial/geo';

const DEFAULT_WS_URL = 'ws://localhost:8000/ws';

function createFallbackState(t: number): TwinState {
  const anchor = { lat: 37.6537, lon: -122.4012, alt: 2 };
  const targetLocal = {
    x: Math.cos(t * 0.4) * 6,
    y: Math.sin(t * 0.4) * 8,
    z: 0
  };

  return {
    timestamp: Date.now(),
    anchor,
    targetWgs84: localToWgs84(anchor, targetLocal),
    robot: {
      base: { x: 0, y: 0, z: 0.35 },
      shoulder: Math.sin(t * 0.8) * 0.7,
      elbow: Math.cos(t * 1.2) * 0.6,
      gripper: { x: Math.cos(t) * 3, y: Math.sin(t) * 3, z: 0.35 },
      carryingBoxId: null
    },
    boxes: [
      {
        id: 'box-1',
        local: { x: -4, y: -3, z: 0.25 },
        size: [0.7, 0.5, 0.5],
        color: [0.87, 0.36, 0.22, 1]
      },
      {
        id: 'box-2',
        local: { x: 2 + Math.sin(t) * 2, y: -1, z: 0.25 },
        size: [0.6, 0.6, 0.5],
        color: [0.31, 0.66, 0.91, 1]
      },
      {
        id: 'box-3',
        local: { x: -1, y: 4, z: 0.25 },
        size: [0.8, 0.5, 0.5],
        color: [0.86, 0.74, 0.24, 1]
      }
    ]
  };
}

export class TwinStateStream {
  private socket: WebSocket | null = null;
  private useFallback = false;
  private statusCallback: (status: string) => void;
  private stateCallback: (state: TwinState) => void;
  private timer: number | null = null;

  constructor(
    onState: (state: TwinState) => void,
    onStatus: (status: string) => void
  ) {
    this.stateCallback = onState;
    this.statusCallback = onStatus;
  }

  connect(url = DEFAULT_WS_URL): void {
    this.statusCallback(`Connecting to ${url}`);

    try {
      this.socket = new WebSocket(url);
    } catch {
      this.startFallback('WebSocket unavailable, using synthetic stream');
      return;
    }

    this.socket.onopen = () => {
      this.statusCallback('Connected to MuJoCo stream');
    };

    this.socket.onmessage = (event) => {
      try {
        const state = JSON.parse(event.data) as TwinState;
        this.stateCallback(state);
      } catch {
        this.statusCallback('Received invalid payload from backend');
      }
    };

    this.socket.onerror = () => {
      this.startFallback('Backend error, using synthetic stream');
    };

    this.socket.onclose = () => {
      this.startFallback('Backend disconnected, using synthetic stream');
    };
  }

  disconnect(): void {
    if (this.socket && this.socket.readyState <= WebSocket.OPEN) {
      this.socket.close();
    }
    if (this.timer !== null) {
      window.clearInterval(this.timer);
      this.timer = null;
    }
  }

  private startFallback(message: string): void {
    if (this.useFallback) {
      return;
    }
    this.useFallback = true;
    this.statusCallback(message);
    this.timer = window.setInterval(() => {
      const t = performance.now() / 1000;
      this.stateCallback(createFallbackState(t));
    }, 1000 / 30);
  }
}
