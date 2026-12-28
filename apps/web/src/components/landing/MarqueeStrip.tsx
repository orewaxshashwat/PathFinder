"use client";

interface MarqueeStripProps {
  items: string[];
  direction?: "left" | "right";
  tone?: "light" | "dark";
}

/** Smooth GPU-composited infinite horizontal sliding marquee that pauses gently on hover. */
export function MarqueeStrip({ items, direction = "left", tone = "light" }: MarqueeStripProps) {
  const repeated = [...items, ...items];
  const isDark = tone === "dark";

  return (
    <div
      className={`relative w-full overflow-hidden border-y py-4 select-none ${
        isDark
          ? "border-white/10 bg-[#0c0c10] text-white/75"
          : "border-black/10 bg-[#ebe8e1] text-[#101012]/80"
      }`}
    >
      <div
        className={`marquee-track flex w-max items-center gap-10 whitespace-nowrap will-change-transform ${
          direction === "left" ? "animate-marquee-left" : "animate-marquee-right"
        }`}
      >
        {repeated.map((label, idx) => (
          <div key={`${label}-${idx}`} className="flex items-center gap-10">
            <span className="font-mono-tech text-[11px] sm:text-xs font-medium uppercase tracking-[0.22em]">
              {label}
            </span>
            <span className="inline-block h-1.5 w-1.5 rounded-full bg-[#ff4d1c]" aria-hidden="true" />
          </div>
        ))}
      </div>
    </div>
  );
}
