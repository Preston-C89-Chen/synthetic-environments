struct Camera {
  viewProj: mat4x4<f32>,
  lightDir: vec4<f32>,
};

@group(0) @binding(0)
var<uniform> camera: Camera;

struct InstanceData {
  model: mat4x4<f32>,
  color: vec4<f32>,
};

@group(0) @binding(1)
var<storage, read> instances: array<InstanceData>;

struct VertexInput {
  @location(0) position: vec3<f32>,
  @location(1) normal: vec3<f32>,
  @builtin(instance_index) instanceIndex: u32,
};

struct VertexOutput {
  @builtin(position) position: vec4<f32>,
  @location(0) worldNormal: vec3<f32>,
  @location(1) color: vec4<f32>,
};

@vertex
fn vs_main(input: VertexInput) -> VertexOutput {
  let instance = instances[input.instanceIndex];
  let worldPos = instance.model * vec4<f32>(input.position, 1.0);

  // w = 0 removes translation so normal only receives rotation/scale.
  let worldNormal = normalize((instance.model * vec4<f32>(input.normal, 0.0)).xyz);

  var out: VertexOutput;
  out.position = camera.viewProj * worldPos;
  out.worldNormal = worldNormal;
  out.color = instance.color;
  return out;
}

@fragment
fn fs_main(input: VertexOutput) -> @location(0) vec4<f32> {
  let L = normalize(camera.lightDir.xyz);
  let N = normalize(input.worldNormal);

  // Basic Lambert term with floor to preserve silhouette readability.
  let diffuse = max(dot(N, -L), 0.18);
  let lit = input.color.rgb * diffuse;
  return vec4<f32>(lit, input.color.a);
}
