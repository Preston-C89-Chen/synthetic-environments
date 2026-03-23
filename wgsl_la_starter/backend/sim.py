from __future__ import annotations

import math
from dataclasses import dataclass

import mujoco
import numpy as np

EARTH_RADIUS_M = 6_378_137.0
DEG_TO_RAD = math.pi / 180.0
RAD_TO_DEG = 180.0 / math.pi

MODEL_XML = """
<mujoco model="warehouse_robot">
  <compiler angle="radian"/>
  <option timestep="0.002" gravity="0 0 -9.81" integrator="RK4"/>

  <default>
    <joint damping="1.5" armature="0.02"/>
    <geom rgba="0.65 0.7 0.8 1" friction="0.8 0.1 0.1"/>
  </default>

  <worldbody>
    <geom name="ground" type="plane" size="12 12 0.1" rgba="0.15 0.18 0.2 1"/>

    <body name="base" pos="0 0 0.35">
      <geom type="box" size="0.35 0.35 0.35" rgba="0.72 0.75 0.82 1"/>

      <body name="link1" pos="0 0 0">
        <joint name="shoulder" type="hinge" axis="0 0 1" range="-3.1415 3.1415"/>
        <geom type="capsule" fromto="0 0 0 2.2 0 0" size="0.09" rgba="0.30 0.72 0.93 1"/>

        <body name="link2" pos="2.2 0 0">
          <joint name="elbow" type="hinge" axis="0 0 1" range="-2.8 2.8"/>
          <geom type="capsule" fromto="0 0 0 1.7 0 0" size="0.08" rgba="0.21 0.84 0.63 1"/>
          <site name="gripper" pos="1.7 0 0" size="0.05" rgba="1 0.2 0.2 1"/>
        </body>
      </body>
    </body>
  </worldbody>

  <actuator>
    <position joint="shoulder" kp="65" ctrlrange="-3.1415 3.1415"/>
    <position joint="elbow" kp="55" ctrlrange="-2.8 2.8"/>
  </actuator>
</mujoco>
"""


@dataclass(frozen=True)
class Wgs84:
  lat: float
  lon: float
  alt: float


def local_to_wgs84(anchor: Wgs84, x: float, y: float, z: float) -> Wgs84:
  lat = anchor.lat + (y / EARTH_RADIUS_M) * RAD_TO_DEG
  lon = anchor.lon + (x / (EARTH_RADIUS_M * math.cos(anchor.lat * DEG_TO_RAD))) * RAD_TO_DEG
  return Wgs84(lat=lat, lon=lon, alt=anchor.alt + z)


class MuJoCoWarehouseSim:
  def __init__(self) -> None:
    self.anchor = Wgs84(lat=37.6537, lon=-122.4012, alt=2.0)

    self.model = mujoco.MjModel.from_xml_string(MODEL_XML)
    self.data = mujoco.MjData(self.model)

    self.shoulder_joint_id = mujoco.mj_name2id(self.model, mujoco.mjtObj.mjOBJ_JOINT, 'shoulder')
    self.elbow_joint_id = mujoco.mj_name2id(self.model, mujoco.mjtObj.mjOBJ_JOINT, 'elbow')
    self.gripper_site_id = mujoco.mj_name2id(self.model, mujoco.mjtObj.mjOBJ_SITE, 'gripper')

    self.shoulder_qpos_idx = self.model.jnt_qposadr[self.shoulder_joint_id]
    self.elbow_qpos_idx = self.model.jnt_qposadr[self.elbow_joint_id]

    self.sim_t = 0.0
    self.active_box = 0
    self.carrying = False

    self.box_ids = ['box-1', 'box-2', 'box-3']
    self.box_positions = np.array(
      [
        [-1.4, -0.8, 0.25],
        [1.2, -1.1, 0.25],
        [0.8, 1.3, 0.25],
      ],
      dtype=np.float64,
    )
    self.box_sizes = np.array(
      [
        [0.70, 0.50, 0.50],
        [0.62, 0.58, 0.50],
        [0.78, 0.52, 0.50],
      ],
      dtype=np.float64,
    )
    self.box_colors = np.array(
      [
        [0.87, 0.36, 0.22, 1.0],
        [0.31, 0.66, 0.91, 1.0],
        [0.86, 0.74, 0.24, 1.0],
      ],
      dtype=np.float64,
    )

  def step(self, dt: float = 1 / 30) -> dict:
    self.sim_t += dt

    target_local = np.array(
      [
        math.cos(self.sim_t * 0.6) * 2.2,
        math.sin(self.sim_t * 0.6) * 1.8,
      ],
      dtype=np.float64,
    )

    box_xy = self.box_positions[self.active_box, :2]
    control_target_xy = target_local if self.carrying else box_xy

    shoulder_target, elbow_target = self._solve_2link_ik(control_target_xy[0], control_target_xy[1])
    self.data.ctrl[0] = shoulder_target
    self.data.ctrl[1] = elbow_target

    substeps = max(1, int(round(dt / self.model.opt.timestep)))
    for _ in range(substeps):
      mujoco.mj_step(self.model, self.data)

    gripper = self.data.site_xpos[self.gripper_site_id].copy()
    gripper_xy = gripper[:2]

    if not self.carrying:
      if np.linalg.norm(gripper_xy - box_xy) < 0.20:
        self.carrying = True
    else:
      self.box_positions[self.active_box, 0] = gripper_xy[0]
      self.box_positions[self.active_box, 1] = gripper_xy[1]
      self.box_positions[self.active_box, 2] = 0.25

      if np.linalg.norm(gripper_xy - target_local) < 0.24:
        self.carrying = False
        self.active_box = (self.active_box + 1) % len(self.box_ids)

    target_wgs = local_to_wgs84(self.anchor, float(target_local[0]), float(target_local[1]), 0.0)

    boxes = []
    for i, box_id in enumerate(self.box_ids):
      boxes.append(
        {
          'id': box_id,
          'local': {
            'x': float(self.box_positions[i, 0]),
            'y': float(self.box_positions[i, 1]),
            'z': float(self.box_positions[i, 2]),
          },
          'size': [
            float(self.box_sizes[i, 0]),
            float(self.box_sizes[i, 1]),
            float(self.box_sizes[i, 2]),
          ],
          'color': [
            float(self.box_colors[i, 0]),
            float(self.box_colors[i, 1]),
            float(self.box_colors[i, 2]),
            float(self.box_colors[i, 3]),
          ],
        }
      )

    carrying_box = self.box_ids[self.active_box] if self.carrying else None

    return {
      'timestamp': int(self.sim_t * 1000),
      'anchor': {
        'lat': self.anchor.lat,
        'lon': self.anchor.lon,
        'alt': self.anchor.alt,
      },
      'targetWgs84': {
        'lat': target_wgs.lat,
        'lon': target_wgs.lon,
        'alt': target_wgs.alt,
      },
      'robot': {
        'base': {'x': 0.0, 'y': 0.0, 'z': 0.35},
        'shoulder': float(self.data.qpos[self.shoulder_qpos_idx]),
        'elbow': float(self.data.qpos[self.elbow_qpos_idx]),
        'gripper': {
          'x': float(gripper[0]),
          'y': float(gripper[1]),
          'z': float(gripper[2]),
        },
        'carryingBoxId': carrying_box,
      },
      'boxes': boxes,
    }

  def _solve_2link_ik(self, x: float, y: float) -> tuple[float, float]:
    l1 = 2.2
    l2 = 1.7

    r = math.hypot(x, y)
    r = max(min(r, l1 + l2 - 1e-4), abs(l1 - l2) + 1e-4)

    cos_elbow = (r * r - l1 * l1 - l2 * l2) / (2.0 * l1 * l2)
    cos_elbow = max(-1.0, min(1.0, cos_elbow))
    elbow = math.acos(cos_elbow)

    # Triangle decomposition: shoulder points at target, then subtract inner triangle angle.
    k1 = l1 + l2 * math.cos(elbow)
    k2 = l2 * math.sin(elbow)
    shoulder = math.atan2(y, x) - math.atan2(k2, k1)

    return shoulder, elbow
