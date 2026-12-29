"use client";

import { useEffect, useRef } from "react";
import * as THREE from "three";
import { motionBus } from "@/lib/scrollBus";
import { GALLERY_CARDS, type GalleryCardSpec } from "./galleryData";
import { createShaderCardMaterial, drawRoundedRect } from "./ShaderCardUtils";

function createGalleryTexture(card: GalleryCardSpec): THREE.CanvasTexture {
  const w = 768;
  const h = 532;
  const canvas = document.createElement("canvas");
  canvas.width = w;
  canvas.height = h;
  const ctx = canvas.getContext("2d")!;

  ctx.clearRect(0, 0, w, h);
  drawRoundedRect(ctx, 4, 4, w - 8, h - 8, 40);

  const bg = ctx.createLinearGradient(0, 0, w, h);
  bg.addColorStop(0, "#121217");
  bg.addColorStop(1, "#050507");
  ctx.fillStyle = bg;
  ctx.fill();

  const glow = ctx.createRadialGradient(w * 0.78, h * 0.22, 10, w * 0.78, h * 0.22, 380);
  glow.addColorStop(0, `${card.accent}48`);
  glow.addColorStop(0.55, `${card.accent}14`);
  glow.addColorStop(1, "rgba(0,0,0,0)");
  ctx.fillStyle = glow;
  ctx.fill();

  ctx.lineWidth = 2.5;
  ctx.strokeStyle = "rgba(255,255,255,0.2)";
  ctx.stroke();

  ctx.strokeStyle = "rgba(255,255,255,0.06)";
  ctx.lineWidth = 1.5;
  ctx.beginPath();
  ctx.moveTo(46, 98);
  ctx.lineTo(w - 46, 98);
  ctx.moveTo(46, h - 126);
  ctx.lineTo(w - 46, h - 126);
  ctx.stroke();

  ctx.font = "500 20px ui-monospace, SFMono-Regular, Menlo, monospace";
  ctx.fillStyle = "rgba(255,255,255,0.6)";
  ctx.fillText(`${card.index}  /  ${card.tag}`, 46, 62);

  ctx.fillStyle = card.accent;
  ctx.beginPath();
  ctx.arc(w - 54, 54, 8, 0, Math.PI * 2);
  ctx.fill();

  ctx.font = "700 136px 'Inter Tight', system-ui, -apple-system, sans-serif";
  ctx.fillStyle = "#ffffff";
  ctx.fillText(card.metric, 46, 286);

  ctx.strokeStyle = `${card.accent}aa`;
  ctx.lineWidth = 2.5;
  ctx.beginPath();
  for (let x = 46; x < w - 46; x += 10) {
    const nx = (x - 46) / (w - 92);
    const y = 352 + Math.sin(nx * Math.PI * 5 + Number(card.index)) * 14 * (1 - Math.abs(nx - 0.5));
    if (x === 46) ctx.moveTo(x, y);
    else ctx.lineTo(x, y);
  }
  ctx.stroke();

  ctx.font = "600 34px 'Inter Tight', system-ui, -apple-system, sans-serif";
  ctx.fillStyle = "#ffffff";
  ctx.fillText(card.title, 46, h - 76);

  ctx.font = "400 20px 'Inter Tight', system-ui, -apple-system, sans-serif";
  ctx.fillStyle = "rgba(255,255,255,0.6)";
  ctx.fillText(card.subtitle, 46, h - 38);

  ctx.strokeStyle = "rgba(255,255,255,0.5)";
  ctx.lineWidth = 2;
  ctx.beginPath();
  ctx.arc(w - 68, h - 62, 24, 0, Math.PI * 2);
  ctx.stroke();
  ctx.font = "500 24px system-ui, sans-serif";
  ctx.fillStyle = "#ffffff";
  ctx.fillText("→", w - 80, h - 54);

  const tex = new THREE.CanvasTexture(canvas);
  tex.anisotropy = 4;
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

import type { ThemeMode } from "@/context/theme";

interface GalleryRibbon3DProps {
  theme?: ThemeMode;
  progressRef: React.MutableRefObject<number>;
  onActiveChange?: (index: number) => void;
}

/**
 * Jesper Landberg-inspired dark WebGL gallery upgraded with GPU GLSL shaders:
 * zero CPU vertex loop, velocity-coupled chromatic aberration, cursor sheen,
 * cylindrical arc bend, and tinted glow reflections over a perspective grid floor.
 */
export default function GalleryRibbon3D({ theme = "light", progressRef, onActiveChange }: GalleryRibbon3DProps) {
  const mountRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const container = mountRef.current;
    if (!container) return;

    const prefersReduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    let renderer: THREE.WebGLRenderer;
    try {
      renderer = new THREE.WebGLRenderer({ antialias: true, powerPreference: "high-performance" });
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
    const bgHex = theme === "dark" ? 0x18191c : 0x000000;
    renderer.setClearColor(bgHex, 1);
    container.appendChild(renderer.domElement);

    const scene = new THREE.Scene();
    scene.fog = new THREE.FogExp2(bgHex, 0.068);

    const camera = new THREE.PerspectiveCamera(46, width / height, 0.1, 80);
    camera.position.set(0, 0.55, 6.2);
    camera.lookAt(0, -0.05, 0);

    const floorGrid = new THREE.GridHelper(52, 52, 0xffffff, 0xffffff);
    floorGrid.position.set(0, -1.78, -4);
    const floorMats = Array.isArray(floorGrid.material) ? floorGrid.material : [floorGrid.material];
    for (const m of floorMats) {
      m.transparent = true;
      m.opacity = 0.14;
    }
    scene.add(floorGrid);

    const cardWidth = 3.55;
    const cardHeight = 2.46;
    const gap = 4.2;
    const maxOffset = (GALLERY_CARDS.length - 1) * gap;

    const geometries: THREE.BufferGeometry[] = [];
    const materials: THREE.Material[] = [];
    const textures: THREE.Texture[] = [];

    const ribbonGroup = new THREE.Group();
    scene.add(ribbonGroup);

    const entries = GALLERY_CARDS.map((card, idx) => {
      const geo = new THREE.PlaneGeometry(cardWidth, cardHeight, 28, 14);
      const tex = createGalleryTexture(card);
      const mat = createShaderCardMaterial(tex, {
        bend: 0.048,
        wave: prefersReduced ? 0 : 1.15,
        sheen: 0.16,
        chroma: prefersReduced ? 0 : 1.6,
      });
      const mesh = new THREE.Mesh(geo, mat);
      mesh.position.set(idx * gap, 0.15, 0);
      ribbonGroup.add(mesh);

      const reflCanvas = document.createElement("canvas");
      reflCanvas.width = 256;
      reflCanvas.height = 128;
      const rctx = reflCanvas.getContext("2d")!;
      const rg = rctx.createRadialGradient(128, 64, 6, 128, 64, 118);
      rg.addColorStop(0, `${card.accent}60`);
      rg.addColorStop(0.5, `${card.accent}1c`);
      rg.addColorStop(1, "rgba(0,0,0,0)");
      rctx.fillStyle = rg;
      rctx.fillRect(0, 0, 256, 128);
      const reflTex = new THREE.CanvasTexture(reflCanvas);
      const reflGeo = new THREE.PlaneGeometry(3.9, 2.3);
      const reflMat = new THREE.MeshBasicMaterial({
        map: reflTex,
        transparent: true,
        depthWrite: false,
        blending: THREE.AdditiveBlending,
      });
      const refl = new THREE.Mesh(reflGeo, reflMat);
      refl.rotation.x = -Math.PI / 2;
      refl.position.set(idx * gap, -1.76, 0.2);
      ribbonGroup.add(refl);

      geometries.push(geo, reflGeo);
      materials.push(mat, reflMat);
      textures.push(tex, reflTex);
      return { mesh, mat, idx };
    });

    let smoothProgress = progressRef.current;
    let lastActive = -1;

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

    const renderLoop = () => {
      const t = clock.getElapsedTime();
      const targetProgress = Math.max(0, Math.min(1, progressRef.current));
      const prev = smoothProgress;
      smoothProgress += (targetProgress - smoothProgress) * (prefersReduced ? 1 : 0.075);
      const ribbonVelocity = (smoothProgress - prev) * 140 + motionBus.smoothVelocity * 0.45;

      const offsetX = smoothProgress * maxOffset;
      ribbonGroup.position.x = -offsetX;
      floorGrid.position.x = -(offsetX % 2);

      const mx = motionBus.smoothPointerX;
      const my = motionBus.smoothPointerY;
      camera.position.x = mx * 0.28;
      camera.position.y = 0.55 - my * 0.16;
      camera.lookAt(0, -0.05, 0);

      const nearestIdx = Math.round(smoothProgress * (GALLERY_CARDS.length - 1));
      if (nearestIdx !== lastActive) {
        lastActive = nearestIdx;
        onActiveChange?.(nearestIdx);
      }

      for (const { mesh, mat, idx } of entries) {
        const worldX = idx * gap - offsetX;
        const distNorm = Math.min(Math.abs(worldX) / 8, 1.5);
        mesh.position.z = -distNorm * distNorm * 1.15;
        mesh.rotation.y = Math.max(-0.42, Math.min(0.42, -worldX * 0.088));
        mesh.rotation.z = prefersReduced ? 0 : Math.max(-0.08, Math.min(0.08, -ribbonVelocity * 0.004));

        mat.uniforms.uVelocity.value = ribbonVelocity;
        mat.uniforms.uTime.value = t;
        mat.uniforms.uPointer.value.set(mx, my);
      }

      renderer.render(scene, camera);
      rafId = window.requestAnimationFrame(renderLoop);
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
  }, [theme, progressRef, onActiveChange]);

  return <div ref={mountRef} className="absolute inset-0 h-full w-full" aria-hidden="true" />;
}
