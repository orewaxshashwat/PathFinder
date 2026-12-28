"use client";

import { useEffect, useRef } from "react";
import * as THREE from "three";

interface OrbitalSpec {
  badge: string;
  title: string;
  metric: string;
  dark: boolean;
  accent: string;
  pos: [number, number, number];
  rot: [number, number, number];
  enterOffset: [number, number];
  speed: number;
  phase: number;
}

const ORBITAL_CARDS: OrbitalSpec[] = [
  { badge: "LAYER 01", title: "Repo Blueprint", metric: "0 tokens", dark: true, accent: "#ff4d1c", pos: [-3.95, 1.55, -2.0], rot: [0.08, 0.36, -0.07], enterOffset: [-2.4, 0.8], speed: 0.52, phase: 0.2 },
  { badge: "LAYER 02", title: "Hybrid RRF", metric: "k = 60", dark: false, accent: "#10b981", pos: [4.1, 1.55, -2.1], rot: [0.06, -0.34, 0.06], enterOffset: [2.4, 0.7], speed: 0.46, phase: 1.4 },
  { badge: "LAYER 03", title: "Grounding Audit", metric: "score 0.95", dark: false, accent: "#ff4d1c", pos: [-4.25, -1.9, -2.1], rot: [-0.08, 0.3, 0.05], enterOffset: [-2.6, -0.9], speed: 0.58, phase: 2.3 },
  { badge: "LAYER 04", title: "Knowledge Cache", metric: "30.56x", dark: true, accent: "#ff4d1c", pos: [4.25, -1.9, -2.2], rot: [-0.07, -0.32, -0.04], enterOffset: [2.6, -0.8], speed: 0.48, phase: 3.1 },
  { badge: "RUST CORE", title: "PyO3 v2", metric: "16.2% .rs", dark: true, accent: "#10b981", pos: [-0.15, 2.05, -3.4], rot: [0.14, 0.02, -0.02], enterOffset: [0, 1.8], speed: 0.4, phase: 0.9 },
  { badge: "VERIFIED", title: "Pytest Suite", metric: "50 / 50", dark: false, accent: "#10b981", pos: [0.25, -2.5, -3.2], rot: [-0.11, -0.04, 0.03], enterOffset: [0, -1.9], speed: 0.44, phase: 4.0 },
];

function createCardTexture(spec: OrbitalSpec): THREE.CanvasTexture {
  const w = 512;
  const h = 340;
  const canvas = document.createElement("canvas");
  canvas.width = w;
  canvas.height = h;
  const ctx = canvas.getContext("2d")!;

  const r = 34;
  ctx.clearRect(0, 0, w, h);

  ctx.beginPath();
  ctx.moveTo(r, 0);
  ctx.lineTo(w - r, 0);
  ctx.quadraticCurveTo(w, 0, w, r);
  ctx.lineTo(w, h - r);
  ctx.quadraticCurveTo(w, h, w - r, h);
  ctx.lineTo(r, h);
  ctx.quadraticCurveTo(0, h, 0, h - r);
  ctx.lineTo(0, r);
  ctx.quadraticCurveTo(0, 0, r, 0);
  ctx.closePath();

  // Warm obsidian or warm bone surface
  if (spec.dark) {
    const bg = ctx.createLinearGradient(0, 0, w, h);
    bg.addColorStop(0, "#141418");
    bg.addColorStop(1, "#09090b");
    ctx.fillStyle = bg;
  } else {
    const bg = ctx.createLinearGradient(0, 0, w, h);
    bg.addColorStop(0, "#fcfbf8");
    bg.addColorStop(1, "#efece4");
    ctx.fillStyle = bg;
  }
  ctx.fill();

  // Subtle accent sheen in upper-right corner
  const glow = ctx.createRadialGradient(w - 50, 50, 8, w - 50, 50, 220);
  glow.addColorStop(0, `${spec.accent}24`);
  glow.addColorStop(1, "rgba(0,0,0,0)");
  ctx.fillStyle = glow;
  ctx.fill();

  ctx.lineWidth = 2;
  ctx.strokeStyle = spec.dark ? "rgba(247,246,242,0.16)" : "rgba(16,16,18,0.14)";
  ctx.stroke();

  // Subtle architectural grid dots
  ctx.fillStyle = spec.dark ? "rgba(247,246,242,0.065)" : "rgba(16,16,18,0.06)";
  for (let gx = 40; gx < w - 20; gx += 32) {
    for (let gy = 96; gy < h - 90; gy += 32) {
      ctx.beginPath();
      ctx.arc(gx, gy, 1.5, 0, Math.PI * 2);
      ctx.fill();
    }
  }

  ctx.font = "500 20px ui-monospace, SFMono-Regular, Menlo, monospace";
  ctx.fillStyle = spec.dark ? "rgba(247,246,242,0.52)" : "rgba(16,16,18,0.5)";
  ctx.fillText(spec.badge, 36, 56);

  // Swiss vermilion / emerald indicator dot
  ctx.fillStyle = spec.accent;
  ctx.beginPath();
  ctx.arc(w - 44, 49, 6.5, 0, Math.PI * 2);
  ctx.fill();

  ctx.font = "700 68px 'Inter Tight', system-ui, -apple-system, sans-serif";
  ctx.fillStyle = spec.dark ? "#f7f6f2" : "#101012";
  ctx.fillText(spec.metric, 36, 200);

  // Fine accent bar beneath metric
  ctx.fillStyle = spec.accent;
  ctx.fillRect(36, 224, 42, 4);

  ctx.font = "500 26px 'Inter Tight', system-ui, -apple-system, sans-serif";
  ctx.fillStyle = spec.dark ? "rgba(247,246,242,0.74)" : "rgba(16,16,18,0.68)";
  ctx.fillText(spec.title, 36, h - 42);

  ctx.fillStyle = spec.dark ? "rgba(247,246,242,0.45)" : "rgba(16,16,18,0.42)";
  ctx.fillText("↗", w - 58, h - 42);

  const tex = new THREE.CanvasTexture(canvas);
  tex.anisotropy = 4;
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

/**
 * Warm alabaster Premotio-inspired WebGL orbital proof cards with smooth perimeter
 * slide-in entrance on mount, cursor parallax, and ResizeObserver sizing.
 */
export default function HeroField3D() {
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

    const grid = new THREE.GridHelper(30, 38, 0x101012, 0x101012);
    grid.position.set(0, -2.9, -2.5);
    const gridMats = Array.isArray(grid.material) ? grid.material : [grid.material];
    for (const m of gridMats) {
      m.transparent = true;
      m.opacity = 0.085;
    }
    scene.add(grid);

    const group = new THREE.Group();
    scene.add(group);

    const geometries: THREE.BufferGeometry[] = [];
    const materials: THREE.Material[] = [];
    const textures: THREE.Texture[] = [];

    const meshes = ORBITAL_CARDS.map((spec) => {
      const geo = new THREE.PlaneGeometry(1.92, 1.275, 8, 8);
      const tex = createCardTexture(spec);
      const mat = new THREE.MeshBasicMaterial({ map: tex, transparent: true, side: THREE.DoubleSide });
      geometries.push(geo);
      materials.push(mat);
      textures.push(tex);
      const mesh = new THREE.Mesh(geo, mat);
      mesh.position.set(...spec.pos);
      mesh.rotation.set(...spec.rot);
      group.add(mesh);
      return { mesh, spec };
    });

    const target = { mx: 0, my: 0 };
    const current = { mx: 0, my: 0 };

    const onPointerMove = (e: PointerEvent) => {
      target.mx = (e.clientX / window.innerWidth - 0.5) * 2;
      target.my = (e.clientY / window.innerHeight - 0.5) * 2;
    };
    window.addEventListener("pointermove", onPointerMove, { passive: true });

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
      const scrollRatio = Math.min(window.scrollY / Math.max(window.innerHeight, 1), 1.6);

      // Smooth cubic ease-out slide-in from perimeter over first 1.2s
      const enterProgress = prefersReduced ? 1 : Math.min(1, Math.max(0, (t - 0.15) / 1.15));
      const enterEase = 1 - Math.pow(1 - enterProgress, 3);
      const slideBack = 1 - enterEase;

      current.mx += (target.mx - current.mx) * 0.055;
      current.my += (target.my - current.my) * 0.055;

      camera.position.x = current.mx * 0.55;
      camera.position.y = 0.1 - current.my * 0.35 - scrollRatio * 0.7;
      camera.position.z = 7.6 + scrollRatio * 2.2;
      camera.lookAt(0, -scrollRatio * 0.2, 0);

      const aspectScale = Math.max(0.86, Math.min(1.18, camera.aspect / 1.55));
      for (const { mesh, spec } of meshes) {
        const floatY = prefersReduced ? 0 : Math.sin(t * spec.speed + spec.phase) * 0.14;
        const spreadX = aspectScale * (1 + scrollRatio * 0.42);
        const spreadY = 1 + scrollRatio * 0.28;
        mesh.position.x = spec.pos[0] * spreadX + spec.enterOffset[0] * slideBack;
        mesh.position.y =
          spec.pos[1] * spreadY +
          spec.enterOffset[1] * slideBack +
          floatY +
          scrollRatio * (spec.pos[1] >= 0 ? 0.55 : -0.35);
        mesh.position.z = spec.pos[2] - scrollRatio * 1.4 - slideBack * 1.2;
        mesh.scale.setScalar(camera.aspect < 1.3 ? 0.72 : 0.84);
        mesh.rotation.x = spec.rot[0] + (prefersReduced ? 0 : Math.cos(t * 0.35 + spec.phase) * 0.04) + current.my * 0.07;
        mesh.rotation.y = spec.rot[1] + (prefersReduced ? 0 : Math.sin(t * 0.4 + spec.phase) * 0.05) + current.mx * 0.1;
      }

      renderer.render(scene, camera);
      if (!prefersReduced) {
        rafId = window.requestAnimationFrame(renderFrame);
      }
    };

    renderFrame();

    return () => {
      window.cancelAnimationFrame(rafId);
      window.removeEventListener("pointermove", onPointerMove);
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
  }, []);

  return (
    <div
      ref={mountRef}
      aria-hidden="true"
      className="pointer-events-none absolute inset-0 z-0 opacity-95"
    />
  );
}
