export type Wgs84Point = {
  lat: number;
  lon: number;
  alt: number;
};

export type LocalPoint = {
  // East in meters
  x: number;
  // North in meters
  y: number;
  // Up in meters
  z: number;
};

export type RobotState = {
  base: LocalPoint;
  shoulder: number;
  elbow: number;
  gripper: LocalPoint;
  carryingBoxId: string | null;
};

export type BoxState = {
  id: string;
  local: LocalPoint;
  size: [number, number, number];
  color: [number, number, number, number];
};

export type TwinState = {
  timestamp: number;
  anchor: Wgs84Point;
  targetWgs84: Wgs84Point;
  robot: RobotState;
  boxes: BoxState[];
};

export type RenderInstance = {
  model: Float32Array;
  color: [number, number, number, number];
};
