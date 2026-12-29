import { Suspense } from "react";
import { WorkbenchClient } from "@/components/workbench/WorkbenchClient";

export default function WorkbenchPage() {
  return (
    <Suspense
      fallback={
        <div className="min-h-screen flex items-center justify-center font-mono-tech text-xs opacity-60">
          Loading workbench…
        </div>
      }
    >
      <WorkbenchClient />
    </Suspense>
  );
}
