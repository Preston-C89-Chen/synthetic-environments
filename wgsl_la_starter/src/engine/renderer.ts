import type { RenderInstance } from '../data/types';
import { initGpuContext, resizeForDpr, type GpuContext } from './gpu-context';
import { createCubeMesh } from './mesh';
import shaderCode from '../shaders/warehouse.wgsl?raw';

const FLOAT_BYTES = 4;
const INSTANCE_FLOATS = 20;
const INSTANCE_BYTES = INSTANCE_FLOATS * FLOAT_BYTES;
const UNIFORM_FLOATS = 20;
const UNIFORM_BYTES = UNIFORM_FLOATS * FLOAT_BYTES;

export class OrbitRenderer {
  private gpu: GpuContext;
  private pipeline: GPURenderPipeline;
  private vertexBuffer: GPUBuffer;
  private indexBuffer: GPUBuffer;
  private indexCount: number;
  private uniformBuffer: GPUBuffer;
  private instanceBuffer: GPUBuffer;
  private bindGroup: GPUBindGroup;
  private depthTexture: GPUTexture | null = null;
  private instanceCapacity = 128;

  static async create(canvas: HTMLCanvasElement): Promise<OrbitRenderer> {
    const gpu = await initGpuContext(canvas);
    return new OrbitRenderer(gpu);
  }

  private constructor(gpu: GpuContext) {
    this.gpu = gpu;

    const device = gpu.device;
    const shaderModule = device.createShaderModule({ code: shaderCode });

    this.pipeline = device.createRenderPipeline({
      layout: 'auto',
      vertex: {
        module: shaderModule,
        entryPoint: 'vs_main',
        buffers: [
          {
            arrayStride: 24,
            attributes: [
              { shaderLocation: 0, offset: 0, format: 'float32x3' },
              { shaderLocation: 1, offset: 12, format: 'float32x3' }
            ]
          }
        ]
      },
      fragment: {
        module: shaderModule,
        entryPoint: 'fs_main',
        targets: [{ format: gpu.format }]
      },
      primitive: {
        topology: 'triangle-list',
        cullMode: 'back'
      },
      depthStencil: {
        format: 'depth24plus',
        depthWriteEnabled: true,
        depthCompare: 'less'
      }
    });

    const mesh = createCubeMesh();
    this.vertexBuffer = this.createStaticBuffer(mesh.vertices, GPUBufferUsage.VERTEX);
    this.indexBuffer = this.createStaticBuffer(mesh.indices, GPUBufferUsage.INDEX);
    this.indexCount = mesh.indices.length;

    this.uniformBuffer = device.createBuffer({
      size: UNIFORM_BYTES,
      usage: GPUBufferUsage.UNIFORM | GPUBufferUsage.COPY_DST
    });

    this.instanceBuffer = device.createBuffer({
      size: this.instanceCapacity * INSTANCE_BYTES,
      usage: GPUBufferUsage.STORAGE | GPUBufferUsage.COPY_DST
    });

    this.bindGroup = this.createBindGroup();
  }

  render(
    instances: RenderInstance[],
    viewProj: Float32Array,
    lightDir: [number, number, number]
  ): void {
    this.ensureDrawableTextures();
    this.ensureInstanceCapacity(instances.length);

    const uniform = new Float32Array(UNIFORM_FLOATS);
    uniform.set(viewProj, 0);
    uniform.set([lightDir[0], lightDir[1], lightDir[2], 0], 16);
    this.gpu.device.queue.writeBuffer(this.uniformBuffer, 0, uniform);

    if (instances.length > 0) {
      const packed = new Float32Array(instances.length * INSTANCE_FLOATS);
      for (let i = 0; i < instances.length; i += 1) {
        const offset = i * INSTANCE_FLOATS;
        packed.set(instances[i].model, offset);
        packed.set(instances[i].color, offset + 16);
      }
      this.gpu.device.queue.writeBuffer(this.instanceBuffer, 0, packed);
    }

    const encoder = this.gpu.device.createCommandEncoder();
    const pass = encoder.beginRenderPass({
      colorAttachments: [
        {
          view: this.gpu.context.getCurrentTexture().createView(),
          clearValue: { r: 0.028, g: 0.032, b: 0.058, a: 1 },
          loadOp: 'clear',
          storeOp: 'store'
        }
      ],
      depthStencilAttachment: {
        view: this.depthTexture!.createView(),
        depthClearValue: 1,
        depthLoadOp: 'clear',
        depthStoreOp: 'store'
      }
    });

    pass.setPipeline(this.pipeline);
    pass.setBindGroup(0, this.bindGroup);
    pass.setVertexBuffer(0, this.vertexBuffer);
    pass.setIndexBuffer(this.indexBuffer, 'uint16');

    if (instances.length > 0) {
      pass.drawIndexed(this.indexCount, instances.length, 0, 0, 0);
    }

    pass.end();
    this.gpu.device.queue.submit([encoder.finish()]);
  }

  destroy(): void {
    this.depthTexture?.destroy();
    this.vertexBuffer.destroy();
    this.indexBuffer.destroy();
    this.uniformBuffer.destroy();
    this.instanceBuffer.destroy();
  }

  private createStaticBuffer(data: Float32Array | Uint16Array, usage: GPUBufferUsageFlags): GPUBuffer {
    const buffer = this.gpu.device.createBuffer({
      size: data.byteLength,
      usage: usage | GPUBufferUsage.COPY_DST,
      mappedAtCreation: true
    });

    if (data instanceof Float32Array) {
      new Float32Array(buffer.getMappedRange()).set(data);
    } else {
      new Uint16Array(buffer.getMappedRange()).set(data);
    }

    buffer.unmap();
    return buffer;
  }

  private createBindGroup(): GPUBindGroup {
    return this.gpu.device.createBindGroup({
      layout: this.pipeline.getBindGroupLayout(0),
      entries: [
        {
          binding: 0,
          resource: {
            buffer: this.uniformBuffer
          }
        },
        {
          binding: 1,
          resource: {
            buffer: this.instanceBuffer
          }
        }
      ]
    });
  }

  private ensureDrawableTextures(): void {
    const resized = resizeForDpr(this.gpu.canvas);
    if (!this.depthTexture || resized) {
      this.depthTexture?.destroy();
      this.depthTexture = this.gpu.device.createTexture({
        size: {
          width: this.gpu.canvas.width,
          height: this.gpu.canvas.height,
          depthOrArrayLayers: 1
        },
        format: 'depth24plus',
        usage: GPUTextureUsage.RENDER_ATTACHMENT
      });
    }
  }

  private ensureInstanceCapacity(instanceCount: number): void {
    if (instanceCount <= this.instanceCapacity) {
      return;
    }

    let newCapacity = this.instanceCapacity;
    while (newCapacity < instanceCount) {
      newCapacity *= 2;
    }

    this.instanceBuffer.destroy();
    this.instanceBuffer = this.gpu.device.createBuffer({
      size: newCapacity * INSTANCE_BYTES,
      usage: GPUBufferUsage.STORAGE | GPUBufferUsage.COPY_DST
    });

    this.instanceCapacity = newCapacity;
    this.bindGroup = this.createBindGroup();
  }
}
