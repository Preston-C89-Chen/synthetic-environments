import { mat4, vec3 } from 'gl-matrix';
import type { LocalPoint, RenderInstance, TwinState } from '../data/types';
import { wgs84ToLocal } from '../spatial/geo';

const ROBOT_LINK_1 = 2.2;
const ROBOT_LINK_2 = 1.7;

function localToWorld(local: LocalPoint): [number, number, number] {
  // Local frame: x=east, y=north, z=up.
  // Render frame: x=east, y=up, z=north.
  return [local.x, local.z, local.y];
}

function modelMatrix(
  position: [number, number, number],
  scale: [number, number, number],
  yaw = 0
): Float32Array {
  const m = mat4.create();
  mat4.fromTranslation(m, position);
  mat4.rotateY(m, m, yaw);
  mat4.scale(m, m, scale);
  return m as Float32Array;
}

function makeInstance(
  position: [number, number, number],
  scale: [number, number, number],
  color: [number, number, number, number],
  yaw = 0
): RenderInstance {
  return {
    model: modelMatrix(position, scale, yaw),
    color
  };
}

function midpoint(a: [number, number, number], b: [number, number, number]): [number, number, number] {
  return [(a[0] + b[0]) * 0.5, (a[1] + b[1]) * 0.5, (a[2] + b[2]) * 0.5];
}

function robotInstances(state: TwinState): RenderInstance[] {
  const robot = state.robot;
  const baseWorld = localToWorld(robot.base);
  const baseTopY = baseWorld[1] + 0.45;

  const shoulder = robot.shoulder;
  const elbow = robot.elbow;
  const theta2 = shoulder + elbow;

  // Planar FK in ground plane. We rotate around world up-axis (Y).
  const joint0: [number, number, number] = [baseWorld[0], baseTopY, baseWorld[2]];
  const joint1: [number, number, number] = [
    joint0[0] + Math.cos(shoulder) * ROBOT_LINK_1,
    baseTopY,
    joint0[2] + Math.sin(shoulder) * ROBOT_LINK_1
  ];
  const joint2: [number, number, number] = [
    joint1[0] + Math.cos(theta2) * ROBOT_LINK_2,
    baseTopY,
    joint1[2] + Math.sin(theta2) * ROBOT_LINK_2
  ];

  const gripperWorld = localToWorld(robot.gripper);

  return [
    makeInstance(baseWorld, [0.85, 0.7, 0.85], [0.75, 0.77, 0.82, 1]),
    makeInstance(midpoint(joint0, joint1), [ROBOT_LINK_1, 0.2, 0.2], [0.33, 0.71, 0.93, 1], shoulder),
    makeInstance(midpoint(joint1, joint2), [ROBOT_LINK_2, 0.18, 0.18], [0.26, 0.85, 0.64, 1], theta2),
    makeInstance(gripperWorld, [0.2, 0.2, 0.2], [0.97, 0.34, 0.21, 1])
  ];
}

export function buildTwinInstances(state: TwinState): RenderInstance[] {
  const instances: RenderInstance[] = [];

  // Warehouse shell.
  instances.push(makeInstance([0, -0.06, 0], [24, 0.12, 18], [0.17, 0.19, 0.22, 1]));
  instances.push(makeInstance([0, 2.2, 9], [24, 4.4, 0.18], [0.26, 0.28, 0.33, 1]));
  instances.push(makeInstance([0, 2.2, -9], [24, 4.4, 0.18], [0.26, 0.28, 0.33, 1]));
  instances.push(makeInstance([12, 2.2, 0], [0.18, 4.4, 18], [0.26, 0.28, 0.33, 1]));
  instances.push(makeInstance([-12, 2.2, 0], [0.18, 4.4, 18], [0.26, 0.28, 0.33, 1]));
  instances.push(makeInstance([0, 4.5, 0], [24, 0.12, 18], [0.2, 0.22, 0.27, 1]));

  // Inbound target from GIS stream.
  const targetLocal = wgs84ToLocal(state.anchor, state.targetWgs84);
  const targetWorld: [number, number, number] = [targetLocal.x, 0.2, targetLocal.y];
  instances.push(makeInstance(targetWorld, [0.45, 0.16, 0.45], [0.95, 0.86, 0.24, 1]));

  // Robot.
  instances.push(...robotInstances(state));

  // Boxes from MuJoCo state.
  for (const box of state.boxes) {
    const worldPos = localToWorld(box.local);
    const [sx, sy, sz] = box.size;
    // Box size is in local axes; swap Y/Z for render axes.
    instances.push(
      makeInstance(worldPos, [sx, sz, sy], box.color)
    );
  }

  return instances;
}

export function cameraViewProj(
  canvasWidth: number,
  canvasHeight: number,
  tSeconds: number
): Float32Array {
  const eye = vec3.fromValues(
    Math.cos(tSeconds * 0.12) * 30,
    15,
    Math.sin(tSeconds * 0.12) * 30
  );
  const center = vec3.fromValues(0, 1.4, 0);
  const up = vec3.fromValues(0, 1, 0);

  const view = mat4.create();
  const proj = mat4.create();
  const viewProj = mat4.create();

  mat4.lookAt(view, eye, center, up);
  mat4.perspective(proj, Math.PI / 4, canvasWidth / canvasHeight, 0.05, 200);

  // We pre-multiply once so shader only does clip = VP * world.
  mat4.multiply(viewProj, proj, view);

  return viewProj as Float32Array;
}
