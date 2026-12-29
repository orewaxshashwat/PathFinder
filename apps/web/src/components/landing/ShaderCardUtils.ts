import * as THREE from "three";

const CARD_VERTEX_SHADER = /* glsl */ `
  uniform float uVelocity;
  uniform float uBend;
  uniform float uWave;
  uniform float uTime;
  varying vec2 vUv;
  varying float vShade;
  varying float vFresnel;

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

    // Approximate surface normal after cylindrical bend for optical Fresnel rim light
    float dzdx = -2.0 * p.x * uBend + cos(p.x * 1.15 + uTime * 1.2) * 1.15 * clampedVel * uWave;
    vec3 bentNormal = normalize(vec3(-dzdx, 0.0, 1.0));
    vec4 mvPos = modelViewMatrix * vec4(p, 1.0);
    vec3 viewNormal = normalize(normalMatrix * bentNormal);
    vec3 viewDir = normalize(-mvPos.xyz);
    vFresnel = pow(1.0 - clamp(abs(dot(viewNormal, viewDir)), 0.0, 1.0), 2.6);

    vShade = clamp(1.0 + p.z * 0.22, 0.72, 1.18);
    gl_Position = projectionMatrix * mvPos;
  }
`;

const CARD_FRAGMENT_SHADER = /* glsl */ `
  uniform sampler2D uTexture;
  uniform float uVelocity;
  uniform float uOpacity;
  uniform vec2 uPointer;
  uniform float uSheen;
  uniform float uChroma;
  uniform float uGlass;
  uniform float uAspect;
  uniform float uCornerRadius;
  uniform float uTime;
  varying vec2 vUv;
  varying float vShade;
  varying float vFresnel;

  float sdRoundBox(vec2 p, vec2 b, float r) {
    vec2 q = abs(p) - b + r;
    return length(max(q, 0.0)) + min(max(q.x, q.y), 0.0) - r;
  }

  void main() {
    // Velocity-coupled RGB chromatic aberration along travel axis (Premotio signature)
    float vel = clamp(abs(uVelocity) * 0.00055, 0.0, 0.016) * uChroma;
    vec2 shift = vec2(vel, vel * 0.28);

    float r = texture2D(uTexture, vUv + shift).r;
    float g = texture2D(uTexture, vUv).g;
    float b = texture2D(uTexture, vUv - shift).b;
    vec4 baseSample = texture2D(uTexture, vUv);
    float a = max(
      max(texture2D(uTexture, vUv + shift).a, baseSample.a),
      texture2D(uTexture, vUv - shift).a
    );

    if (a < 0.01) discard;

    vec3 color = vec3(r, g, b) * vShade;

    // Subtle directional glass sheen reacting to cursor position
    vec2 lightPos = vec2(0.5 + uPointer.x * 0.45, 0.5 - uPointer.y * 0.4);
    float spec = pow(max(0.0, 1.0 - distance(vUv, lightPos)), 3.2) * uSheen;
    color += vec3(spec);

    float finalAlpha = a * uOpacity;

    if (uGlass > 0.01) {
      // Rounded-box SDF aligned with the 2D canvas card corners so highlights never clip square
      vec2 p = (vUv - 0.5) * vec2(uAspect, 1.0);
      vec2 halfExtents = vec2(uAspect * 0.5 - 0.012, 0.5 - 0.012);
      float d = sdRoundBox(p, halfExtents, uCornerRadius);
      float mask = 1.0 - smoothstep(-0.002, 0.006, d);

      // Sweeping diagonal optical reflection band across the glass pane (kept crisp without washing out micro-labels)
      float diagPos = (vUv.x * 0.78 + vUv.y * 0.62) - (0.58 + uPointer.x * 0.22 - uPointer.y * 0.14 + sin(uTime * 0.35) * 0.06);
      float diagStreak = exp(-(diagPos * diagPos) * 32.0) * 0.13 * uGlass;
      float fineHighlight = exp(-((diagPos + 0.08) * (diagPos + 0.08)) * 200.0) * 0.10 * uGlass;

      // Top-left directional beveled glass rim following rounded corners
      float bevelBand = (1.0 - smoothstep(0.0, 0.032, abs(d))) * smoothstep(-0.018, 0.004, -d);
      float dirWeight = clamp(0.45 + (1.0 - vUv.x) * 0.35 + vUv.y * 0.35, 0.22, 1.15);
      float cornerBevel = bevelBand * dirWeight * 0.32 * uGlass;

      // Grazing-angle Fresnel edge sheen as cards twist in 3D space
      float fresnelGlow = vFresnel * 0.34 * uGlass * mask;

      // Subtle chromatic glass dispersion along the outer bevel rim
      vec3 rimTint = mix(vec3(0.86, 0.94, 1.0), vec3(1.0, 0.97, 0.94), vUv.x);
      color += (rimTint * (cornerBevel + fresnelGlow) + vec3(diagStreak + fineHighlight)) * mask;
      finalAlpha = clamp(finalAlpha + (cornerBevel * 0.65 + fresnelGlow * 0.45 + (diagStreak + fineHighlight) * 0.55) * mask, 0.0, 1.0);
    } else {
      // Subtle inner rim highlight for non-SDF card modes
      float edge = min(min(vUv.x, 1.0 - vUv.x), min(vUv.y, 1.0 - vUv.y));
      float rim = (1.0 - smoothstep(0.0, 0.025, edge)) * uSheen * 0.9;
      color += vec3(rim);
    }

    gl_FragColor = vec4(color, finalAlpha);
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
    glass?: number;
    aspect?: number;
    cornerRadius?: number;
    depthWrite?: boolean;
  },
): THREE.ShaderMaterial {
  return new THREE.ShaderMaterial({
    vertexShader: CARD_VERTEX_SHADER,
    fragmentShader: CARD_FRAGMENT_SHADER,
    transparent: true,
    depthWrite: options?.depthWrite ?? true,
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
      uGlass: { value: options?.glass ?? 0.0 },
      uAspect: { value: options?.aspect ?? 1.5 },
      uCornerRadius: { value: options?.cornerRadius ?? 0.085 },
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
