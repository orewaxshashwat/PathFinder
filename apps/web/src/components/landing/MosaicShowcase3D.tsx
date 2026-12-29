"use client";

import { useEffect, useRef } from "react";
import * as THREE from "three";
import type { ThemeMode } from "@/context/theme";
import { motionBus } from "@/lib/scrollBus";
import { createShaderCardMaterial, drawRoundedRect } from "./ShaderCardUtils";

interface MosaicCardSpec {
  code: string;
  title: string;
  sub: string;
  accent: string;
  invert?: boolean;
}

const MOSAIC_CARDS: MosaicCardSpec[] = [
  { code: "AST", title: "Symbols Mapped", sub: "Python · TS · JS · Rust", accent: "#60a5fa", invert: true },
  { code: "RRF", title: "k = 60 Fusion", sub: "BM25 + ChromaDB", accent: "#34d399" },
  { code: "GAP", title: "Contradiction", sub: "equilibrium vs transient", accent: "#f59e0b", invert: true },
  { code: "SHA", title: "Blob-SHA Delta", sub: "0 wasted fetches", accent: "#f472b6" },
  { code: "SSE", title: "Live Event Bus", sub: "after_seq replay", accent: "#38bdf8" },
  { code: "PDF", title: "Export Ready", sub: "Report + BibTeX", accent: "#a78bfa", invert: true },
  { code: "PYO3", title: "30.56× Faster", sub: "RustKnowledgeIndex", accent: "#fb923c", invert: true },
  { code: "RAM", title: "Zero Key Disk", sub: "ContextVar only", accent: "#22c55e" },
  { code: "PLAN", title: "Diff Blueprint", sub: "Target files + tests", accent: "#60a5fa" },
  { code: "LINK", title: "TinySearch", sub: "Verified bridge refs", accent: "#eab308", invert: true },
  { code: "BYOK", title: "4-Tier Router", sub: "Gemini → Groq → Ollama", accent: "#a78bfa" },
  { code: "PASS", title: "50 / 50 Pytest", sub: "6 / 6 Cargo native", accent: "#34d399", invert: true },
];

function createFrostGrainPattern(ctx: CanvasRenderingContext2D, isDarkCard: boolean): CanvasPattern | null {
  const tile = document.createElement("canvas");
  tile.width = 96;
  tile.height = 96;
  const g = tile.getContext("2d");
  if (!g) return null;
  const img = g.createImageData(96, 96);
  const data = img.data;
  for (let i = 0; i < data.length; i += 4) {
    const shade = isDarkCard ? 255 : Math.random() > 0.5 ? 255 : 18;
    const alpha = Math.floor(Math.random() * (isDarkCard ? 14 : 11));
    data[i] = shade;
    data[i + 1] = shade;
    data[i + 2] = shade;
    data[i + 3] = alpha;
  }
  g.putImageData(img, 0, 0);
  return ctx.createPattern(tile, "repeat");
}

function createMosaicTexture(spec: MosaicCardSpec, theme: ThemeMode): THREE.CanvasTexture {
  const w = 780;
  const h = 510;
  const pad = 6;
  const radius = 44;
  const canvas = document.createElement("canvas");
  canvas.width = w;
  canvas.height = h;
  const ctx = canvas.getContext("2d")!;

  const isDarkScene = theme === "dark";
  const isGlassBlack = Boolean(spec.invert);
  // Keep distinct smoked glass black + frosted opal glass white in BOTH light and dark themes
  const useLightText = isGlassBlack;

  ctx.clearRect(0, 0, w, h);

  // Clip all optical layers cleanly inside the rounded glass pane
  ctx.save();
  drawRoundedRect(ctx, pad, pad, w - pad * 2, h - pad * 2, radius);
  ctx.clip();

  // 1. Translucent optical glass body gradient
  const body = ctx.createLinearGradient(0, 0, w, h);
  if (isGlassBlack) {
    if (isDarkScene) {
      body.addColorStop(0, "rgba(28, 30, 42, 0.72)");
      body.addColorStop(0.52, "rgba(10, 11, 16, 0.54)");
      body.addColorStop(1, "rgba(4, 5, 8, 0.68)");
    } else {
      body.addColorStop(0, "rgba(24, 26, 34, 0.84)");
      body.addColorStop(0.55, "rgba(9, 10, 14, 0.68)");
      body.addColorStop(1, "rgba(4, 5, 8, 0.80)");
    }
  } else if (isDarkScene) {
    // Luminous frosted opal-white glass on solid black canvas so black/white glass alternates clearly
    body.addColorStop(0, "rgba(248, 250, 255, 0.82)");
    body.addColorStop(0.52, "rgba(222, 230, 244, 0.62)");
    body.addColorStop(1, "rgba(232, 239, 250, 0.74)");
  } else {
    // Frosted milk-white glass on light editorial canvas
    body.addColorStop(0, "rgba(255, 255, 255, 0.80)");
    body.addColorStop(0.52, "rgba(245, 247, 251, 0.52)");
    body.addColorStop(1, "rgba(232, 238, 246, 0.64)");
  }
  ctx.fillStyle = body;
  ctx.fillRect(0, 0, w, h);

  // 2. Soft internal accent refraction near the top-right status dot
  const accentGlow = ctx.createRadialGradient(w * 0.84, h * 0.16, 8, w * 0.84, h * 0.16, 360);
  accentGlow.addColorStop(0, `${spec.accent}${isGlassBlack ? "48" : isDarkScene ? "28" : "24"}`);
  accentGlow.addColorStop(1, "rgba(0,0,0,0)");
  ctx.fillStyle = accentGlow;
  ctx.fillRect(0, 0, w, h);

  // Subtle secondary cool refraction pooling bottom-left for depth
  const coolPool = ctx.createRadialGradient(w * 0.14, h * 0.88, 12, w * 0.14, h * 0.88, 300);
  coolPool.addColorStop(
    0,
    isGlassBlack
      ? "rgba(186, 230, 253, 0.11)"
      : isDarkScene
        ? "rgba(186, 230, 253, 0.20)"
        : "rgba(186, 230, 253, 0.22)",
  );
  coolPool.addColorStop(1, "rgba(0,0,0,0)");
  ctx.fillStyle = coolPool;
  ctx.fillRect(0, 0, w, h);

  // 3. Top-left curved specular reflection dome
  const topSheen = ctx.createRadialGradient(w * 0.16, h * 0.04, 10, w * 0.18, h * 0.12, 340);
  topSheen.addColorStop(
    0,
    isGlassBlack
      ? "rgba(255,255,255,0.18)"
      : isDarkScene
        ? "rgba(255,255,255,0.48)"
        : "rgba(255,255,255,0.55)",
  );
  topSheen.addColorStop(1, "rgba(255,255,255,0)");
  ctx.fillStyle = topSheen;
  ctx.fillRect(0, 0, w, h);

  // 4. Diagonal optical glass reflection streak across the upper pane
  const streak = ctx.createLinearGradient(0, 0, w * 0.82, h * 0.82);
  if (isGlassBlack) {
    streak.addColorStop(0.18, "rgba(255,255,255,0)");
    streak.addColorStop(0.34, "rgba(255,255,255,0.10)");
    streak.addColorStop(0.41, "rgba(255,255,255,0.03)");
    streak.addColorStop(0.55, "rgba(255,255,255,0)");
  } else {
    streak.addColorStop(0.18, "rgba(255,255,255,0)");
    streak.addColorStop(0.35, "rgba(255,255,255,0.48)");
    streak.addColorStop(0.43, "rgba(255,255,255,0.14)");
    streak.addColorStop(0.58, "rgba(255,255,255,0)");
  }
  ctx.fillStyle = streak;
  ctx.fillRect(0, 0, w, h);

  // 5. Fine frosted micro-grain texture inside the glass pane
  const grain = createFrostGrainPattern(ctx, useLightText);
  if (grain) {
    ctx.fillStyle = grain;
    ctx.fillRect(0, 0, w, h);
  }

  // 6. Subtle etched top highlight hairline bar (thick-glass slab cue)
  const topBar = ctx.createLinearGradient(pad, 0, w - pad, 0);
  topBar.addColorStop(0, "rgba(255,255,255,0)");
  topBar.addColorStop(
    0.25,
    isGlassBlack ? "rgba(255,255,255,0.42)" : isDarkScene ? "rgba(255,255,255,0.58)" : "rgba(255,255,255,0.98)",
  );
  topBar.addColorStop(0.75, isGlassBlack ? "rgba(255,255,255,0.12)" : "rgba(255,255,255,0.35)");
  topBar.addColorStop(1, "rgba(255,255,255,0)");
  ctx.fillStyle = topBar;
  ctx.fillRect(pad + radius * 0.5, pad + 2, w - pad * 2 - radius, 2.5);

  ctx.restore();

  // 7. Crisp inner glass bevel stroke (directional top-left bright → bottom-right soft)
  const innerRim = ctx.createLinearGradient(0, 0, w, h);
  if (isGlassBlack) {
    innerRim.addColorStop(0, "rgba(255,255,255,0.28)");
    innerRim.addColorStop(0.5, "rgba(255,255,255,0.06)");
    innerRim.addColorStop(1, "rgba(255,255,255,0.14)");
  } else if (isDarkScene) {
    innerRim.addColorStop(0, "rgba(255,255,255,0.42)");
    innerRim.addColorStop(0.5, "rgba(255,255,255,0.10)");
    innerRim.addColorStop(1, "rgba(255,255,255,0.22)");
  } else {
    innerRim.addColorStop(0, "rgba(255,255,255,1.0)");
    innerRim.addColorStop(0.45, "rgba(255,255,255,0.48)");
    innerRim.addColorStop(1, "rgba(255,255,255,0.88)");
  }
  drawRoundedRect(ctx, pad + 3, pad + 3, w - (pad + 3) * 2, h - (pad + 3) * 2, radius - 3);
  ctx.lineWidth = 2.5;
  ctx.strokeStyle = innerRim;
  ctx.stroke();

  // 8. Outer optical rim (high contrast edge silhouette)
  const outerRim = ctx.createLinearGradient(0, 0, w, h);
  if (isGlassBlack) {
    outerRim.addColorStop(0, "rgba(255,255,255,0.62)");
    outerRim.addColorStop(0.45, "rgba(255,255,255,0.16)");
    outerRim.addColorStop(1, "rgba(255,255,255,0.34)");
  } else if (isDarkScene) {
    outerRim.addColorStop(0, "rgba(255,255,255,0.76)");
    outerRim.addColorStop(0.45, "rgba(255,255,255,0.22)");
    outerRim.addColorStop(1, "rgba(255,255,255,0.46)");
  } else {
    outerRim.addColorStop(0, "rgba(13,13,16,0.16)");
    outerRim.addColorStop(0.5, "rgba(13,13,16,0.10)");
    outerRim.addColorStop(1, "rgba(13,13,16,0.18)");
  }
  drawRoundedRect(ctx, pad, pad, w - pad * 2, h - pad * 2, radius);
  ctx.lineWidth = 2.2;
  ctx.strokeStyle = outerRim;
  ctx.stroke();

  // 9. Etched typography drawn cleanly over the glass core
  ctx.save();
  ctx.font = "600 28px ui-monospace, SFMono-Regular, Menlo, monospace";
  if (useLightText) {
    ctx.shadowColor = "rgba(0,0,0,0.45)";
    ctx.shadowBlur = 8;
    ctx.fillStyle = spec.accent;
  } else {
    ctx.shadowColor = "rgba(255,255,255,0.85)";
    ctx.shadowOffsetY = 1;
    ctx.fillStyle = "rgba(13,13,16,0.78)";
  }
  ctx.fillText(spec.code, 52, 82);

  // Luminous status dot with soft glass halo
  ctx.shadowColor = spec.accent;
  ctx.shadowBlur = isGlassBlack ? 12 : 6;
  ctx.fillStyle = spec.accent;
  ctx.beginPath();
  ctx.arc(w - 62, 72, 9, 0, Math.PI * 2);
  ctx.fill();
  ctx.restore();

  // Subtle etched divider rule above subtitle
  ctx.strokeStyle = useLightText ? "rgba(255,255,255,0.16)" : "rgba(13,13,16,0.11)";
  ctx.lineWidth = 1.5;
  ctx.beginPath();
  ctx.moveTo(52, h - 118);
  ctx.lineTo(w - 52, h - 118);
  ctx.stroke();

  // Hero card title with etched contrast shadow
  ctx.save();
  ctx.font = "700 66px 'Inter Tight', system-ui, -apple-system, sans-serif";
  if (useLightText) {
    ctx.shadowColor = "rgba(0,0,0,0.48)";
    ctx.shadowBlur = 14;
    ctx.shadowOffsetY = 2;
    ctx.fillStyle = "#ffffff";
  } else {
    ctx.shadowColor = "rgba(255,255,255,0.92)";
    ctx.shadowBlur = 0;
    ctx.shadowOffsetY = 1.5;
    ctx.fillStyle = "rgba(13,13,16,0.94)";
  }
  ctx.fillText(spec.title, 52, 276);
  ctx.restore();

  // Subtitle metadata with crisp contrast across both glass variants
  ctx.save();
  ctx.font = "500 32px ui-monospace, SFMono-Regular, Menlo, monospace";
  if (useLightText) {
    ctx.shadowColor = "rgba(0,0,0,0.4)";
    ctx.shadowBlur = 8;
    ctx.fillStyle = "rgba(255,255,255,0.78)";
  } else {
    ctx.shadowColor = "rgba(255,255,255,0.75)";
    ctx.shadowOffsetY = 1;
    ctx.fillStyle = "rgba(13,13,16,0.74)";
  }
  ctx.fillText(spec.sub, 52, h - 62);
  ctx.restore();

  const tex = new THREE.CanvasTexture(canvas);
  tex.anisotropy = 4;
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

interface MosaicShowcase3DProps {
  theme: ThemeMode;
  progressRef: React.MutableRefObject<number>;
}

/**
 * Premotio-signature 3D diagonal tilted card mosaic unfolding smoothly through
 * perspective space with GPU-driven cylindrical bend and velocity RGB aberration.
 */
export default function MosaicShowcase3D({ theme, progressRef }: MosaicShowcase3DProps) {
  const mountRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const container = mountRef.current;
    if (!container) return;

    const prefersReduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    let renderer: THREE.WebGLRenderer;
    try {
      renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true, powerPreference: "high-performance" });
    } catch {
      return;
    }

    const width = container.clientWidth || window.innerWidth;
    const height = container.clientHeight || window.innerHeight;
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.setSize(width, height, false);
    renderer.domElement.style.width = "100%";
    renderer.domElement.style.height = "100%";
    renderer.domElement.style.display = "block";
    renderer.setClearColor(0x000000, 0);
    container.appendChild(renderer.domElement);

    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(46, width / height, 0.1, 100);
    camera.position.set(0, 0, 11.1);

    const stage = new THREE.Group();
    stage.position.y = -0.14;
    scene.add(stage);

    const geometries: THREE.BufferGeometry[] = [];
    const materials: THREE.ShaderMaterial[] = [];
    const textures: THREE.Texture[] = [];

    // Arrange 12 cards in a diagonal tilted 4x3 curved spatial field
    const cols = 4;
    const rows = 3;
    const colGap = 2.76;
    const rowGap = 1.92;

    const items = MOSAIC_CARDS.map((spec, idx) => {
      const col = idx % cols;
      const row = Math.floor(idx / cols);
      const baseX = (col - (cols - 1) / 2) * colGap;
      const baseY = ((rows - 1) / 2 - row) * rowGap;
      const baseZ = -Math.abs(col - 1.5) * 0.42;

      const geo = new THREE.PlaneGeometry(2.25, 1.47, 18, 10);
      const tex = createMosaicTexture(spec, theme);
      const mat = createShaderCardMaterial(tex, {
        bend: 0.055,
        wave: prefersReduced ? 0 : 0.85,
        sheen: theme === "dark" ? 0.13 : 0.09,
        chroma: prefersReduced ? 0 : 0.68,
        glass: 1.0,
        aspect: 780 / 510,
        cornerRadius: 44 / 510,
        depthWrite: false,
      });
      const mesh = new THREE.Mesh(geo, mat);
      mesh.position.set(baseX, baseY, baseZ);
      stage.add(mesh);

      geometries.push(geo);
      materials.push(mat);
      textures.push(tex);
      return { mesh, mat, baseX, baseY, baseZ, col, row, idx };
    });

    const syncSize = () => {
      if (!container) return;
      const w = container.clientWidth || window.innerWidth;
      const h = container.clientHeight || window.innerHeight;
      if (w <= 0 || h <= 0) return;
      camera.aspect = w / h;
      camera.updateProjectionMatrix();
      renderer.setSize(w, h, false);
    };
    const resizeObserver = new ResizeObserver(syncSize);
    resizeObserver.observe(container);
    window.addEventListener("resize", syncSize);

    let smoothP = progressRef.current;
    let rafId = 0;
    const clock = new THREE.Clock();

    const renderLoop = () => {
      const t = clock.getElapsedTime();
      smoothP += (progressRef.current - smoothP) * (prefersReduced ? 1 : 0.08);
      const centered = (smoothP - 0.5) * 2; // -1 .. +1
      const vel = motionBus.smoothVelocity;
      const mx = motionBus.smoothPointerX;
      const my = motionBus.smoothPointerY;

      // Diagonal theatrical twist as the user scrolls through the mosaic band
      stage.rotation.z = -0.14 + centered * 0.16;
      stage.rotation.y = centered * -0.22 + mx * 0.14;
      stage.rotation.x = 0.08 - my * 0.08;
      stage.position.z = -Math.abs(centered) * 1.15;

      for (const it of items) {
        const direction = it.row % 2 === 0 ? -1 : 1;
        const driftX = centered * direction * 1.45;
        const scatterZ = Math.sin(smoothP * Math.PI) * 0.65 * (it.idx % 3 === 0 ? 1 : -0.6);
        const bob = prefersReduced ? 0 : Math.sin(t * 0.7 + it.idx * 0.6) * 0.08;

        it.mesh.position.x = it.baseX + driftX;
        it.mesh.position.y = it.baseY + bob;
        it.mesh.position.z = it.baseZ + scatterZ;
        it.mesh.rotation.y = centered * 0.12 * direction;

        it.mat.uniforms.uVelocity.value = vel + centered * 8;
        it.mat.uniforms.uTime.value = t;
        it.mat.uniforms.uPointer.value.set(mx, my);
      }

      renderer.render(scene, camera);
      if (!prefersReduced) {
        rafId = window.requestAnimationFrame(renderLoop);
      }
    };

    renderLoop();

    return () => {
      window.cancelAnimationFrame(rafId);
      window.removeEventListener("resize", syncSize);
      resizeObserver.disconnect();
      geometries.forEach((g) => g.dispose());
      materials.forEach((m) => m.dispose());
      textures.forEach((tx) => tx.dispose());
      renderer.dispose();
      if (renderer.domElement.parentNode === container) {
        container.removeChild(renderer.domElement);
      }
    };
  }, [theme, progressRef]);

  return <div ref={mountRef} className="absolute inset-0 h-full w-full" aria-hidden="true" />;
}
