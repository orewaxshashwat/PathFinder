"use client";

interface RulerTicksProps {
  tone?: "light" | "dark";
}

const TICK_COUNT = 28;

/** Signature Premotio vertical ruler ticks along left and right viewport margins. */
export function RulerTicks({ tone = "light" }: RulerTicksProps) {
  const color = tone === "dark" ? "bg-white/25" : "bg-black/20";
  const colorMajor = tone === "dark" ? "bg-white/55" : "bg-black/45";

  return (
    <div aria-hidden="true" className="pointer-events-none absolute inset-y-8 inset-x-0 z-10 hidden md:block">
      <div className="absolute left-4 inset-y-0 flex flex-col justify-between items-start">
        {Array.from({ length: TICK_COUNT }).map((_, i) => (
          <span
            key={`l-${i}`}
            className={`block h-px ${i % 5 === 0 ? `w-3.5 ${colorMajor}` : `w-2 ${color}`}`}
          />
        ))}
      </div>
      <div className="absolute right-4 inset-y-0 flex flex-col justify-between items-end">
        {Array.from({ length: TICK_COUNT }).map((_, i) => (
          <span
            key={`r-${i}`}
            className={`block h-px ${i % 5 === 0 ? `w-3.5 ${colorMajor}` : `w-2 ${color}`}`}
          />
        ))}
      </div>
    </div>
  );
}
