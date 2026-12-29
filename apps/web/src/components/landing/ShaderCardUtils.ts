import * as THREE from "three";

const CARD_VERTEX_SHADER = /* glsl */ `
  uniform float uVelocity;
  uniform float uBend;
  uniform float uWave;
  uniform float uTime;
  varying vec2 vUv;
  varying float vShade;

  void main() {
    vUv = uv;
    vec3 p = position;

    // Cylindrical horizontal arc curvature (GPU-accelerated at 60fps)
    p.z += -(p.x * p.x) * uBend;

    // Velocity-coupled dynamic flag/warp flex inspired by Premotio & Jesper Landberg
    float clampedVel = clamp(uVelocity, -40.0, 40.0) * 0.01;
    p.z += sin(p.x * 1.15 + uTime * 1.2) * clampedVel * uWave;
    p.y += sin(p.x * 0.9) * abs(clampedVel) * 0.08 * uWave;
    p.x += (p.y * p.y) * clampedVel * 0.055 * uWave;

    vShade = clamp(1.0 + p.z * 0.22, 0.72, 1.18);
    gl_Position = projectionMatrix * modelViewMatrix * vec4(p, 1.0);
  }
`;

const CARD_FRAGMENT_SHADER = /* glsl */ `
  uniform sampler2D uTexture;
  uniform float uVelocity;
  uniform float uOpacity;
  uniform vec2 uPointer;
  uniform float uSheen;
  uniform float uChroma;
  varying vec2 vUv;
  varying float vShade;

  void main() {
    // Velocity-coupled RGB chromatic aberration along travel axis (Premotio signature)
    float vel = clamp(abs(uVelocity) * 0.00055, 0.0, 0.016) * uChroma;
    vec2 shift = vec2(vel, vel * 0.28);

    float r = texture2D(uTexture, vUv + shift).r;
    float g = texture2D(uTexture, vUv).g;
    float b = texture2D(uTexture, vUv - shift).b;
    float a = max(
      max(texture2D(uTexture, vUv + shift).a, texture2D(uTexture, vUv).a),
      texture2D(uTexture, vUv - shift).a
    );

    if (a < 0.01) discard;

    vec3 color = vec3(r, g, b) * vShade;

    // Subtle directional glass sheen reacting to cursor position
    vec2 lightPos = vec2(0.5 + uPointer.x * 0.45, 0.5 - uPointer.y * 0.4);
    float spec = pow(max(0.0, 1.0 - distance(vUv, lightPos)), 3.2) * uSheen;
    color += vec3(spec);

    // Subtle inner rim highlight
    float edge = min(min(vUv.x, 1.0 - vUv.x), min(vUv.y, 1.0 - vUv.y));
    float rim = (1.0 - smoothstep(0.0, 0.025, edge)) * uSheen * 0.9;
    color += vec3(rim);

    gl_FragColor = vec4(color, a * uOpacity);
  }
`;

export function createShaderCardMaterial(
  texture: THREE.Texture,
  options?: {
    bend?: number;
    wave?: number;
    sheen?: number;
    chroma?: number;
    opacity?: number;
  },
): THREE.ShaderMaterial {
  return new THREE.ShaderMaterial({
    vertexShader: CARD_VERTEX_SHADER,
    fragmentShader: CARD_FRAGMENT_SHADER,
    transparent: true,
    side: THREE.DoubleSide,
    uniforms: {
      uTexture: { value: texture },
      uVelocity: { value: 0 },
      uBend: { value: options?.bend ?? 0.045 },
      uWave: { value: options?.wave ?? 0.7 },
      uTime: { value: 0 },
      uOpacity: { value: options?.opacity ?? 1.0 },
      uPointer: { value: new THREE.Vector2(0, 0) },
      uSheen: { value: options?.sheen ?? 0.14 },
      uChroma: { value: options?.chroma ?? 1.0 },
    },
  });
}

export function drawRoundedRect(
  ctx: CanvasRenderingContext2D,
  x: number,
  y: number,
  w: number,
  h: number,
  r: number,
): void {
  ctx.beginPath();
  ctx.moveTo(x + r, y);
  ctx.lineTo(x + w - r, y);
  ctx.quadraticCurveTo(x + w, y, x + w, y + r);
  ctx.lineTo(x + w, y + h - r);
  ctx.quadraticCurveTo(x + w, y + h, x + w - r, y + h);
  ctx.lineTo(x + r, y + h);
  ctx.quadraticCurveTo(x, y + h, x, y + h - r);
  ctx.lineTo(x, y + r);
  ctx.quadraticCurveTo(x, y, x + r, y);
  ctx.closePath();
}
