"use client";

import gsap from "gsap";
import { ScrollTrigger } from "gsap/ScrollTrigger";
import Lenis from "lenis";
import { useEffect, type ReactNode } from "react";
import { motionBus, stepMotionBus } from "@/lib/scrollBus";

gsap.registerPlugin(ScrollTrigger);

/**
 * Weighted Lenis smooth scrolling synchronized to GSAP's ticker and feeding
 * real-time scroll & pointer velocity directly into `motionBus` for 60fps GLSL shaders.
 */
export function LenisProvider({ children }: { children: ReactNode }) {
  useEffect(() => {
    if (typeof window === "undefined") return;
    const prefersReduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

    const onPointerMove = (e: PointerEvent) => {
      motionBus.pointerX = (e.clientX / window.innerWidth - 0.5) * 2;
      motionBus.pointerY = (e.clientY / window.innerHeight - 0.5) * 2;
    };
    window.addEventListener("pointermove", onPointerMove, { passive: true });

    if (prefersReduced) {
      return () => window.removeEventListener("pointermove", onPointerMove);
    }

    const lenis = new Lenis({
      lerp: 0.068,
      smoothWheel: true,
      wheelMultiplier: 0.92,
      touchMultiplier: 1.4,
    });

    lenis.on("scroll", (e: { scroll: number; velocity: number }) => {
      motionBus.scrollY = e.scroll;
      motionBus.scrollVelocity = e.velocity;
      ScrollTrigger.update();
    });

    const onTick = (time: number) => {
      lenis.raf(time * 1000);
      stepMotionBus();
    };
    gsap.ticker.add(onTick);
    gsap.ticker.lagSmoothing(0);

    return () => {
      window.removeEventListener("pointermove", onPointerMove);
      gsap.ticker.remove(onTick);
      lenis.destroy();
    };
  }, []);

  return <>{children}</>;
}
