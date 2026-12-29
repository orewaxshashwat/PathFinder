"use client";

import { useEffect, useRef } from "react";
import * as THREE from "three";
import { motionBus } from "@/lib/scrollBus";
import type { ThemeMode } from "@/context/theme";
import { createShaderCardMaterial, drawRoundedRect } from "./ShaderCardUtils";

interface OrbitalSpec {
  badge: string;
  title: string;
  metric: string;
  accent: string;
  darkVariant: boolean;
  pos: [number, number, number];
  rot: [number, number, number];
  speed: number;
  phase: number;
}

const ORBITAL_CARDS: OrbitalSpec[] = [
  { badge: "LAYER 01", title: "Repo Blueprint", metric: "0 tokens", accent: "#60a5fa", darkVariant: true, pos: [-4.1, 1.55, -2.0], rot: [0.09, 0.38, -0.07], speed: 0.52, phase: 0.2 },
  { badge: "LAYER 02", title: "Hybrid RRF", metric: "k = 60", accent: "#34d399", darkVariant: true, pos: [4.2, 1.52, -2.1], rot: [0.06, -0.36, 0.06], speed: 0.46, phase: 1.4 },
  { badge: "LAYER 03", title: "Grounding Audit", metric: "score 0.95", accent: "#a78bfa", darkVariant: true, pos: [-4.25, -2.05, -2.1], rot: [-0.08, 0.32, 0.05], speed: 0.58, phase: 2.3 },
  { badge: "LAYER 04", title: "Knowledge Cache", metric: "30.56x", accent: "#f472b6", darkVariant: true, pos: [4.25, -1.9, -2.2], rot: [-0.07, -0.34, -0.04], speed: 0.48, phase: 3.1 },
  { badge: "RUST CORE", title: "PyO3 v2", metric: "16.2% .rs", accent: "#f59e0b", darkVariant: true, pos: [-0.15, 2.08, -3.5], rot: [0.15, 0.02, -0.02], speed: 0.4, phase: 0.9 },
  { badge: "VERIFIED", title: "Pytest Suite", metric: "50 / 50", accent: "#38bdf8", darkVariant: true, pos: [0.25, -2.52, -3.2], rot: [-0.12, -0.04, 0.03], speed: 0.44, phase: 4.0 },
];

function createCardTexture(spec: OrbitalSpec, theme: ThemeMode): THREE.CanvasTexture {
  const w = 640;
  const h = 424;
  const canvas = document.createElement("canvas");
  canvas.width = w;
  canvas.height = h;
  const ctx = canvas.getContext("2d")!;

  // Light mode keeps dark obsidian cards; Dark mode switches them to luminous frosted white glass
  const useDarkCard = theme === "dark" ? false : spec.darkVariant;
  const isDarkWhiteGlass = theme === "dark";
  const pad = 4;
  const radius = 42;
  ctx.clearRect(0, 0, w, h);

  if (isDarkWhiteGlass) {
    ctx.save();
    drawRoundedRect(ctx, pad, pad, w - pad * 2, h - pad * 2, radius);
    ctx.clip();

    const grad = ctx.createLinearGradient(0, 0, w, h);
    grad.addColorStop(0, "rgba(252, 253, 255, 0.90)");
    grad.addColorStop(0.54, "rgba(232, 237, 246, 0.74)");
    grad.addColorStop(1, "rgba(240, 244, 251, 0.84)");
    ctx.fillStyle = grad;
    ctx.fillRect(0, 0, w, h);

    // Subtle colored subsystem refraction near the top-right indicator dot
    const rg = ctx.createRadialGradient(w * 0.85, h * 0.16, 10, w * 0.85, h * 0.16, 280);
    rg.addColorStop(0, `${spec.accent}2e`);
    rg.addColorStop(1, "rgba(255,255,255,0)");
    ctx.fillStyle = rg;
    ctx.fillRect(0, 0, w, h);

    // Diagonal optical glass reflection streak
    const streak = ctx.createLinearGradient(0, 0, w * 0.85, h * 0.85);
    streak.addColorStop(0.16, "rgba(255,255,255,0)");
    streak.addColorStop(0.34, "rgba(255,255,255,0.52)");
    streak.addColorStop(0.42, "rgba(255,255,255,0.14)");
    streak.addColorStop(0.56, "rgba(255,255,255,0)");
    ctx.fillStyle = streak;
    ctx.fillRect(0, 0, w, h);

    ctx.restore();

    // Inner & outer beveled white glass edges
    const innerRim = ctx.createLinearGradient(0, 0, w, h);
    innerRim.addColorStop(0, "rgba(255,255,255,1)");
    innerRim.addColorStop(0.5, "rgba(255,255,255,0.48)");
    innerRim.addColorStop(1, "rgba(255,255,255,0.88)");
    drawRoundedRect(ctx, pad + 2, pad + 2, w - (pad + 2) * 2, h - (pad + 2) * 2, radius - 2);
    ctx.lineWidth = 2.4;
    ctx.strokeStyle = innerRim;
    ctx.stroke();

    drawRoundedRect(ctx, pad, pad, w - pad * 2, h - pad * 2, radius);
    ctx.lineWidth = 2;
    ctx.strokeStyle = "rgba(255,255,255,0.75)";
    ctx.stroke();
  } else {
    drawRoundedRect(ctx, pad, pad, w - pad * 2, h - pad * 2, radius);

    if (useDarkCard) {
      const grad = ctx.createLinearGradient(0, 0, w, h);
      grad.addColorStop(0, "#121216");
      grad.addColorStop(1, "#08080b");
      ctx.fillStyle = grad;
    } else {
      const grad = ctx.createLinearGradient(0, 0, w, h);
      grad.addColorStop(0, "#ffffff");
      grad.addColorStop(1, "#f2f2f5");
      ctx.fillStyle = grad;
    }
    ctx.fill();

    // Subtle accent glow on dark cards for architectural depth
    if (useDarkCard) {
      const rg = ctx.createRadialGradient(w * 0.85, h * 0.15, 8, w * 0.85, h * 0.15, 280);
      rg.addColorStop(0, `${spec.accent}3a`);
      rg.addColorStop(1, "rgba(0,0,0,0)");
      ctx.fillStyle = rg;
      ctx.fill();
    }

    ctx.lineWidth = 2.5;
    ctx.strokeStyle = useDarkCard ? "rgba(255,255,255,0.16)" : "rgba(13,13,16,0.14)";
    ctx.stroke();
  }

  // Subtle architectural grid dots
  ctx.fillStyle = useDarkCard ? "rgba(255,255,255,0.065)" : "rgba(18,19,22,0.06)";
  for (let gx = 48; gx < w - 32; gx += 36) {
    for (let gy = 112; gy < h - 100; gy += 36) {
      ctx.beginPath();
      ctx.arc(gx, gy, 1.8, 0, Math.PI * 2);
      ctx.fill();
    }
  }

  // Badge label
  ctx.font = "600 22px ui-monospace, SFMono-Regular, Menlo, monospace";
  ctx.fillStyle = useDarkCard ? "rgba(255,255,255,0.55)" : "rgba(18,19,22,0.62)";
  ctx.fillText(spec.badge, 44, 68);

  // Accent dot
  ctx.save();
  ctx.fillStyle = useDarkCard || isDarkWhiteGlass ? spec.accent : "#0d0d10";
  if (isDarkWhiteGlass) {
    ctx.shadowColor = spec.accent;
    ctx.shadowBlur = 8;
  }
  ctx.beginPath();
  ctx.arc(w - 52, 60, 7.5, 0, Math.PI * 2);
  ctx.fill();
  ctx.restore();

  // Hero metric
  ctx.font = "700 84px 'Inter Tight', system-ui, -apple-system, sans-serif";
  ctx.fillStyle = useDarkCard ? "#ffffff" : "#141518";
  ctx.fillText(spec.metric, 44, 246);

  // Hairline rule
  ctx.strokeStyle = useDarkCard ? "rgba(255,255,255,0.1)" : "rgba(18,19,22,0.12)";
  ctx.lineWidth = 1.5;
  ctx.beginPath();
  ctx.moveTo(44, h - 98);
  ctx.lineTo(w - 44, h - 98);
  ctx.stroke();

  // Footer title
  ctx.font = "500 30px 'Inter Tight', system-ui, -apple-system, sans-serif";
  ctx.fillStyle = useDarkCard ? "rgba(255,255,255,0.78)" : "rgba(18,19,22,0.76)";
  ctx.fillText(spec.title, 44, h - 46);

  ctx.fillStyle = useDarkCard ? "rgba(255,255,255,0.45)" : "rgba(18,19,22,0.52)";
  ctx.fillText("↗", w - 72, h - 46);

  const tex = new THREE.CanvasTexture(canvas);
  tex.anisotropy = 4;
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

/**
 * Premotio-level orbital WebGL hero scene using custom GLSL shader cards:
 * GPU cylindrical curvature, velocity-coupled RGB chromatic aberration,
 * cursor-reactive glass specular sweep, and live White ↔ Solid Black adaptation.
 */
export default function HeroField3D({ theme }: { theme: ThemeMode }) {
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
    const camera = new THREE.PerspectiveCamera(42, width / height, 0.1, 100);
    camera.position.set(0, 0.1, 7.6);

    const gridColor = theme === "dark" ? 0xffffff : 0x0d0d10;
    const grid = new THREE.GridHelper(34, 42, gridColor, gridColor);
    grid.position.set(0, -2.9, -2.5);
    const gridMats = Array.isArray(grid.material) ? grid.material : [grid.material];
    for (const m of gridMats) {
      m.transparent = true;
      m.opacity = theme === "dark" ? 0.12 : 0.08;
    }
    scene.add(grid);

    const group = new THREE.Group();
    scene.add(group);

    const geometries: THREE.BufferGeometry[] = [];
    const materials: THREE.ShaderMaterial[] = [];
    const textures: THREE.Texture[] = [];

    const meshes = ORBITAL_CARDS.map((spec) => {
      const geo = new THREE.PlaneGeometry(1.94, 1.28, 22, 12);
      const tex = createCardTexture(spec, theme);
      const mat = createShaderCardMaterial(tex, {
        bend: 0.06,
        wave: prefersReduced ? 0 : 0.75,
        sheen: theme === "dark" ? 0.1 : 0.12,
        chroma: prefersReduced ? 0 : theme === "dark" ? 0.65 : 1.15,
        glass: theme === "dark" ? 1.0 : 0.0,
        aspect: 640 / 424,
        cornerRadius: 42 / 424,
        depthWrite: theme !== "dark",
      });
      geometries.push(geo);
      materials.push(mat);
      textures.push(tex);
      const mesh = new THREE.Mesh(geo, mat);
      mesh.position.set(...spec.pos);
      mesh.rotation.set(...spec.rot);
      group.add(mesh);
      return { mesh, spec, mat };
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

    let rafId = 0;
    const clock = new THREE.Clock();

    const renderFrame = () => {
      const t = clock.getElapsedTime();
      const scrollRatio = Math.min(window.scrollY / Math.max(window.innerHeight, 1), 1.8);
      const mx = motionBus.smoothPointerX;
      const my = motionBus.smoothPointerY;
      const vel = motionBus.smoothVelocity;

      camera.position.x = mx * 0.58;
      camera.position.y = 0.1 - my * 0.34 - scrollRatio * 0.65;
      camera.position.z = 7.6 + scrollRatio * 2.4;
      camera.lookAt(0, -scrollRatio * 0.18, 0);

      // Subtle floor breathing drift
      grid.position.z = -2.5 + ((t * 0.25) % 0.8);

      const aspectScale = Math.max(0.86, Math.min(1.18, camera.aspect / 1.55));
      for (const { mesh, spec, mat } of meshes) {
        const floatY = prefersReduced ? 0 : Math.sin(t * spec.speed + spec.phase) * 0.16;
        const spreadX = aspectScale * (1 + scrollRatio * 0.44);
        const spreadY = 1 + scrollRatio * 0.32;
        mesh.position.x = spec.pos[0] * spreadX;
        mesh.position.y = spec.pos[1] * spreadY + floatY + scrollRatio * (spec.pos[1] >= 0 ? 0.55 : -0.35);
        mesh.position.z = spec.pos[2] - scrollRatio * 1.65;
        mesh.scale.setScalar(camera.aspect < 1.3 ? 0.72 : 0.84);
        mesh.rotation.x = spec.rot[0] + (prefersReduced ? 0 : Math.cos(t * 0.36 + spec.phase) * 0.04) + my * 0.09;
        mesh.rotation.y = spec.rot[1] + (prefersReduced ? 0 : Math.sin(t * 0.42 + spec.phase) * 0.05) + mx * 0.12;

        // Feed real velocity & cursor directly to GPU shader uniforms (0 React re-renders)
        mat.uniforms.uVelocity.value = vel;
        mat.uniforms.uTime.value = t;
        mat.uniforms.uPointer.value.set(mx, my);
      }

      renderer.render(scene, camera);
      if (!prefersReduced) {
        rafId = window.requestAnimationFrame(renderFrame);
      }
    };

    renderFrame();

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
  }, [theme]);

  return (
    <div
      ref={mountRef}
      aria-hidden="true"
      className="pointer-events-none absolute inset-0 z-0 opacity-95"
    />
  );
}
