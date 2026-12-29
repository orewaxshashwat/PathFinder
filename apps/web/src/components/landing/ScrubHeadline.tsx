"use client";

import gsap from "gsap";
import { ScrollTrigger } from "gsap/ScrollTrigger";
import { useEffect, useRef } from "react";

gsap.registerPlugin(ScrollTrigger);

interface ScrubHeadlineProps {
  words: string[];
  className?: string;
  tone?: "light" | "dark";
}

/**
 * Premotio-style scroll-scrubbed word opacity reveal:
 * each word transitions smoothly from muted grey to stark ink as the user scrolls past.
 */
export function ScrubHeadline({ words, className = "", tone = "light" }: ScrubHeadlineProps) {
  const containerRef = useRef<HTMLHeadingElement>(null);

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;

    const prefersReduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const wordEls = el.querySelectorAll<HTMLSpanElement>("[data-scrub-word]");

    if (prefersReduced) {
      gsap.set(wordEls, { opacity: 1 });
      return;
    }

    const ctx = gsap.context(() => {
      gsap.fromTo(
        wordEls,
        { opacity: tone === "dark" ? 0.16 : 0.15 },
        {
          opacity: 1,
          stagger: 0.12,
          ease: "none",
          scrollTrigger: {
            trigger: el,
            start: "top 82%",
            end: "bottom 42%",
            scrub: 0.45,
          },
        },
      );
    }, el);

    return () => ctx.revert();
  }, [tone]);

  return (
    <h2 ref={containerRef} className={className}>
      {words.map((word, idx) => (
        <span key={`${word}-${idx}`} data-scrub-word className="inline-block mr-[0.26em] last:mr-0 will-change-[opacity]">
          {word}
        </span>
      ))}
    </h2>
  );
}
