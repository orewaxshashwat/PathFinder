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

function createMosaicTexture(spec: MosaicCardSpec, theme: ThemeMode): THREE.CanvasTexture {
  const w = 520;
  const h = 340;
  const canvas = document.createElement("canvas");
  canvas.width = w;
  canvas.height = h;
  const ctx = canvas.getContext("2d")!;

  const isDarkCard = theme === "dark" ? true : Boolean(spec.invert);
  ctx.clearRect(0, 0, w, h);
  drawRoundedRect(ctx, 3, 3, w - 6, h - 6, 30);
  ctx.fillStyle = isDarkCard ? (theme === "dark" ? "#0f0f13" : "#0d0d10") : "#ffffff";
  ctx.fill();

  if (isDarkCard) {
    const g = ctx.createRadialGradient(w * 0.8, h * 0.15, 5, w * 0.8, h * 0.15, 240);
    g.addColorStop(0, `${spec.accent}35`);
    g.addColorStop(1, "rgba(0,0,0,0)");
    ctx.fillStyle = g;
    ctx.fill();
  }

  ctx.lineWidth = 2;
  ctx.strokeStyle = isDarkCard ? "rgba(255,255,255,0.16)" : "rgba(13,13,16,0.12)";
  ctx.stroke();

  ctx.font = "500 18px ui-monospace, SFMono-Regular, Menlo, monospace";
  ctx.fillStyle = isDarkCard ? spec.accent : "rgba(13,13,16,0.5)";
  ctx.fillText(spec.code, 34, 54);

  ctx.fillStyle = spec.accent;
  ctx.beginPath();
  ctx.arc(w - 42, 48, 6, 0, Math.PI * 2);
  ctx.fill();

  ctx.font = "700 44px 'Inter Tight', system-ui, -apple-system, sans-serif";
  ctx.fillStyle = isDarkCard ? "#ffffff" : "#0d0d10";
  ctx.fillText(spec.title, 34, 188);

  ctx.font = "400 22px ui-monospace, SFMono-Regular, Menlo, monospace";
  ctx.fillStyle = isDarkCard ? "rgba(255,255,255,0.52)" : "rgba(13,13,16,0.5)";
  ctx.fillText(spec.sub, 34, h - 48);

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
    camera.position.set(0, 0, 10.2);

    const stage = new THREE.Group();
    scene.add(stage);

    const geometries: THREE.BufferGeometry[] = [];
    const materials: THREE.ShaderMaterial[] = [];
    const textures: THREE.Texture[] = [];

    // Arrange 12 cards in a diagonal tilted 4x3 curved spatial field
    const cols = 4;
    const rows = 3;
    const colGap = 2.65;
    const rowGap = 1.85;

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
        sheen: theme === "dark" ? 0.18 : 0.1,
        chroma: prefersReduced ? 0 : 1.35,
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
