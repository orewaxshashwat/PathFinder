"use client";

import { useEffect, useRef } from "react";
import * as THREE from "three";
import { GALLERY_CARDS, type GalleryCardSpec } from "./galleryData";

function createGalleryTexture(card: GalleryCardSpec): THREE.CanvasTexture {
  const w = 720;
  const h = 500;
  const canvas = document.createElement("canvas");
  canvas.width = w;
  canvas.height = h;
  const ctx = canvas.getContext("2d")!;

  const r = 36;
  ctx.clearRect(0, 0, w, h);

  // Rounded clip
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

  // Deep obsidian gradient with subtle project-tinted glow (Jesper signature)
  const bg = ctx.createLinearGradient(0, 0, w, h);
  bg.addColorStop(0, "#101014");
  bg.addColorStop(1, "#060608");
  ctx.fillStyle = bg;
  ctx.fill();

  const glow = ctx.createRadialGradient(w * 0.78, h * 0.22, 10, w * 0.78, h * 0.22, 360);
  glow.addColorStop(0, `${card.accent}42`);
  glow.addColorStop(0.55, `${card.accent}12`);
  glow.addColorStop(1, "rgba(0,0,0,0)");
  ctx.fillStyle = glow;
  ctx.fill();

  // Fine architectural border
  ctx.lineWidth = 2;
  ctx.strokeStyle = "rgba(255,255,255,0.18)";
  ctx.stroke();

  // Subtle internal lines
  ctx.strokeStyle = "rgba(255,255,255,0.06)";
  ctx.lineWidth = 1;
  ctx.beginPath();
  ctx.moveTo(42, 92);
  ctx.lineTo(w - 42, 92);
  ctx.moveTo(42, h - 118);
  ctx.lineTo(w - 42, h - 118);
  ctx.stroke();

  // Top metadata
  ctx.font = "500 18px ui-monospace, SFMono-Regular, Menlo, monospace";
  ctx.fillStyle = "rgba(255,255,255,0.58)";
  ctx.fillText(`${card.index}  /  ${card.tag}`, 42, 58);

  // Accent dot top right
  ctx.fillStyle = card.accent;
  ctx.beginPath();
  ctx.arc(w - 50, 51, 7, 0, Math.PI * 2);
  ctx.fill();

  // Monumental center metric
  ctx.font = "700 128px 'Inter Tight', system-ui, -apple-system, sans-serif";
  ctx.fillStyle = "#ffffff";
  ctx.fillText(card.metric, 42, 268);

  // Small accent waveform line
  ctx.strokeStyle = `${card.accent}99`;
  ctx.lineWidth = 2;
  ctx.beginPath();
  for (let x = 42; x < w - 42; x += 10) {
    const nx = (x - 42) / (w - 84);
    const y = 330 + Math.sin(nx * Math.PI * 5 + Number(card.index)) * 12 * (1 - Math.abs(nx - 0.5));
    if (x === 42) ctx.moveTo(x, y);
    else ctx.lineTo(x, y);
  }
  ctx.stroke();

  // Bottom-left title + subtitle
  ctx.font = "600 32px 'Inter Tight', system-ui, -apple-system, sans-serif";
  ctx.fillStyle = "#ffffff";
  ctx.fillText(card.title, 42, h - 72);

  ctx.font = "400 19px 'Inter Tight', system-ui, -apple-system, sans-serif";
  ctx.fillStyle = "rgba(255,255,255,0.58)";
  ctx.fillText(card.subtitle, 42, h - 36);

  // Bottom-right circular arrow badge (Jesper Landberg detail)
  ctx.strokeStyle = "rgba(255,255,255,0.45)";
  ctx.lineWidth = 2;
  ctx.beginPath();
  ctx.arc(w - 64, h - 58, 22, 0, Math.PI * 2);
  ctx.stroke();
  ctx.font = "500 22px system-ui, sans-serif";
  ctx.fillStyle = "#ffffff";
  ctx.fillText("→", w - 75, h - 50);

  const tex = new THREE.CanvasTexture(canvas);
  tex.anisotropy = 4;
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

interface GalleryRibbon3DProps {
  /** Normalized scroll progress [0..1] scrubbed externally by ScrollTrigger. */
  progressRef: React.MutableRefObject<number>;
  onActiveChange?: (index: number) => void;
}

/**
 * Jesper Landberg-inspired pitch-black WebGL gallery:
 * Receding perspective wireframe grid floor + horizontal curved 3D card ribbon
 * with velocity-driven wave curvature and tinted floor glow reflections.
 */
export default function GalleryRibbon3D({ progressRef, onActiveChange }: GalleryRibbon3DProps) {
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
    renderer.setClearColor(0x000000, 1);
    container.appendChild(renderer.domElement);

    const scene = new THREE.Scene();
    scene.fog = new THREE.FogExp2(0x000000, 0.068);

    const camera = new THREE.PerspectiveCamera(46, width / height, 0.1, 80);
    camera.position.set(0, 0.55, 6.2);
    camera.lookAt(0, -0.05, 0);

    // Receding perspective wireframe floor grid
    const floorGrid = new THREE.GridHelper(48, 48, 0xffffff, 0xffffff);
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
      const geo = new THREE.PlaneGeometry(cardWidth, cardHeight, 24, 12);
      const basePos = new Float32Array(geo.attributes.position.array);
      const tex = createGalleryTexture(card);
      const mat = new THREE.MeshBasicMaterial({ map: tex, transparent: true });
      const mesh = new THREE.Mesh(geo, mat);
      mesh.position.set(idx * gap, 0.15, 0);
      ribbonGroup.add(mesh);

      // Subtle colored reflection glow disc projected onto the wireframe floor beneath each card
      const reflCanvas = document.createElement("canvas");
      reflCanvas.width = 256;
      reflCanvas.height = 128;
      const rctx = reflCanvas.getContext("2d")!;
      const rg = rctx.createRadialGradient(128, 64, 6, 128, 64, 118);
      rg.addColorStop(0, `${card.accent}55`);
      rg.addColorStop(0.5, `${card.accent}18`);
      rg.addColorStop(1, "rgba(0,0,0,0)");
      rctx.fillStyle = rg;
      rctx.fillRect(0, 0, 256, 128);
      const reflTex = new THREE.CanvasTexture(reflCanvas);
      const reflGeo = new THREE.PlaneGeometry(3.8, 2.2);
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
      return { mesh, geo, basePos, idx };
    });

    let smoothProgress = progressRef.current;
    let lastActive = -1;
    let pointerX = 0;
    let pointerY = 0;

    const onPointerMove = (e: PointerEvent) => {
      pointerX = (e.clientX / window.innerWidth - 0.5) * 2;
      pointerY = (e.clientY / window.innerHeight - 0.5) * 2;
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
    const renderLoop = () => {
      const targetProgress = Math.max(0, Math.min(1, progressRef.current));
      const prev = smoothProgress;
      smoothProgress += (targetProgress - smoothProgress) * (prefersReduced ? 1 : 0.085);
      const velocity = (smoothProgress - prev) * 48;

      const offsetX = smoothProgress * maxOffset;
      ribbonGroup.position.x = -offsetX;

      // Subtle floor parallax following ribbon travel
      floorGrid.position.x = -(offsetX % 2);
      camera.position.x = pointerX * 0.28;
      camera.position.y = 0.55 - pointerY * 0.16;
      camera.lookAt(0, -0.05, 0);

      // Determine active centered card
      const nearestIdx = Math.round(smoothProgress * (GALLERY_CARDS.length - 1));
      if (nearestIdx !== lastActive) {
        lastActive = nearestIdx;
        onActiveChange?.(nearestIdx);
      }

      // Dynamic cylindrical ribbon curvature + subtle velocity wave twist
      for (const { mesh, geo, basePos, idx } of entries) {
        const worldX = idx * gap - offsetX;
        const distNorm = Math.min(Math.abs(worldX) / 8, 1.5);
        mesh.position.z = -distNorm * distNorm * 1.15;
        mesh.rotation.y = Math.max(-0.42, Math.min(0.42, -worldX * 0.085));
        mesh.rotation.z = prefersReduced ? 0 : Math.max(-0.08, Math.min(0.08, -velocity * 0.015));

        if (!prefersReduced) {
          const posAttr = geo.attributes.position as THREE.BufferAttribute;
          const arr = posAttr.array as Float32Array;
          const count = posAttr.count;
          for (let i = 0; i < count; i++) {
            const ix = i * 3;
            const bx = basePos[ix];
            const by = basePos[ix + 1];
            const wave = Math.sin(bx * 0.8 + by * 0.4) * velocity * 0.06;
            const arch = -(bx * bx) * 0.045;
            arr[ix + 2] = basePos[ix + 2] + arch + wave;
          }
          posAttr.needsUpdate = true;
        }
      }

      renderer.render(scene, camera);
      rafId = window.requestAnimationFrame(renderLoop);
    };

    renderLoop();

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
  }, [progressRef, onActiveChange]);

  return <div ref={mountRef} className="absolute inset-0 h-full w-full" aria-hidden="true" />;
}
