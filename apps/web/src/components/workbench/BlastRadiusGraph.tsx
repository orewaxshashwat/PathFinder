"use client";

import "@xyflow/react/dist/style.css";

import {
  Background,
  Controls,
  MarkerType,
  MiniMap,
  ReactFlow,
  type Edge,
  type Node,
} from "@xyflow/react";
import { useMemo, useState } from "react";
import type { RepoBlueprint, SoftwarePlan } from "@/types/api";
import { type EvidenceSelection, shortenPath } from "./types";

interface BlastRadiusGraphProps {
  isDark: boolean;
  blueprints: RepoBlueprint[];
  softwarePlan?: SoftwarePlan | null;
  onSelectEvidence: (sel: EvidenceSelection) => void;
}

const MAX_VISIBLE_NODES = 36;

/**
 * Interactive blast-radius import graph using a deterministic BFS hop-depth layout
 * (depth 0 = edited target files → depth 1+ = reverse-import dependents).
 * Avoids heavy layout engines while visually communicating real propagation depth.
 */
export function BlastRadiusGraph({
  isDark,
  blueprints,
  softwarePlan,
  onSelectEvidence,
}: BlastRadiusGraphProps) {
  const [repoIdx, setRepoIdx] = useState(0);
  const bp = blueprints[repoIdx] ?? blueprints[0];

  const { nodes, edges, truncatedCount } = useMemo(() => {
    if (!bp) return { nodes: [] as Node[], edges: [] as Edge[], truncatedCount: 0 };

    const rev = bp.reverse_import_graph ?? {};
    const targetPaths = (softwarePlan?.target_changes ?? []).map((c) => c.file_path);
    const blastPaths = softwarePlan?.blast_radius_files ?? [];

    // Choose seed nodes: target changes in this repo, else highest-fanout files
    let seeds = targetPaths.filter((p) => p in (bp.file_profiles ?? {}) || p in rev);
    if (seeds.length === 0) {
      seeds = blastPaths.filter((p) => p in (bp.file_profiles ?? {}) || p in rev).slice(0, 5);
    }
    if (seeds.length === 0) {
      seeds = Object.entries(rev)
        .sort((a, b) => b[1].length - a[1].length)
        .slice(0, 4)
        .map(([k]) => k);
    }
    if (seeds.length === 0) {
      seeds = Object.keys(bp.file_profiles ?? {}).slice(0, 6);
    }

    // BFS layer assignment
    const depthMap = new Map<string, number>();
    const queue: Array<{ path: string; depth: number }> = [];
    for (const seed of seeds) {
      if (!depthMap.has(seed)) {
        depthMap.set(seed, 0);
        queue.push({ path: seed, depth: 0 });
      }
    }

    const edgePairs: Array<[string, string]> = [];
    const seenEdges = new Set<string>();

    while (queue.length > 0 && depthMap.size < MAX_VISIBLE_NODES) {
      const curr = queue.shift()!;
      if (curr.depth >= 3) continue;
      for (const dep of rev[curr.path] ?? []) {
        const edgeKey = `${curr.path}->${dep}`;
        if (!seenEdges.has(edgeKey)) {
          seenEdges.add(edgeKey);
          edgePairs.push([curr.path, dep]);
        }
        if (!depthMap.has(dep) && depthMap.size < MAX_VISIBLE_NODES) {
          depthMap.set(dep, curr.depth + 1);
          queue.push({ path: dep, depth: curr.depth + 1 });
        }
      }
    }

    // Group by depth column
    const byDepth = new Map<number, string[]>();
    for (const [path, depth] of depthMap.entries()) {
      const bucket = byDepth.get(depth) ?? [];
      bucket.push(path);
      byDepth.set(depth, bucket);
    }

    const colGap = 290;
    const rowGap = 96;
    const builtNodes: Node[] = [];

    for (const [depth, paths] of Array.from(byDepth.entries()).sort((a, b) => a[0] - b[0])) {
      const totalH = (paths.length - 1) * rowGap;
      paths.forEach((path, idx) => {
        const profile = bp.file_profiles?.[path];
        const parts = path.split("/");
        const fileName = parts[parts.length - 1] || path;
        const dir = parts.length > 1 ? shortenPath(parts.slice(0, -1).join("/"), 28) : ".";
        const symCount = profile?.symbols?.length ?? 0;
        const isRoot = depth === 0;
        const isDirect = depth === 1;

        builtNodes.push({
          id: path,
          position: { x: depth * colGap, y: idx * rowGap - totalH / 2 },
          data: {
            label: (
              <div className="text-left leading-tight">
                <div className="flex items-center justify-between gap-2 mb-1">
                  <span
                    className="font-mono-tech text-[9px] uppercase tracking-[0.12em]"
                    style={{
                      color: isRoot
                        ? isDark
                          ? "#6ee7b7"
                          : "#047857"
                        : isDirect
                          ? isDark
                            ? "#7dd3fc"
                            : "#0369a1"
                          : isDark
                            ? "rgba(255,255,255,0.5)"
                            : "rgba(13,13,16,0.5)",
                    }}
                  >
                    {isRoot ? "target · d0" : `impact · d${depth}`}
                  </span>
                  <span className="font-mono-tech text-[9px] opacity-55">
                    {symCount} sym
                  </span>
                </div>
                <div className="text-xs font-semibold truncate">{fileName}</div>
                <div className="font-mono-tech text-[9px] opacity-50 truncate">{dir}</div>
              </div>
            ),
          },
          style: {
            width: 224,
            borderRadius: 16,
            padding: "10px 12px",
            background: isDark
              ? isRoot
                ? "rgba(16, 185, 129, 0.14)"
                : isDirect
                  ? "rgba(56, 189, 248, 0.11)"
                  : "rgba(32, 33, 38, 0.92)"
              : isRoot
                ? "rgba(16, 185, 129, 0.10)"
                : isDirect
                  ? "rgba(14, 165, 233, 0.08)"
                  : "rgba(255, 255, 255, 0.92)",
            color: isDark ? "#f4f4f6" : "#0d0d10",
            border: isRoot
              ? isDark
                ? "1px solid rgba(52, 211, 153, 0.45)"
                : "1px solid rgba(5, 150, 105, 0.4)"
              : isDirect
                ? isDark
                  ? "1px solid rgba(56, 189, 248, 0.35)"
                  : "1px solid rgba(2, 132, 199, 0.3)"
                : isDark
                  ? "1px solid rgba(255, 255, 255, 0.16)"
                  : "1px solid rgba(13, 13, 16, 0.14)",
            boxShadow: isDark ? "0 10px 28px rgba(0,0,0,0.4)" : "0 8px 20px rgba(13,13,16,0.08)",
            cursor: "pointer",
          },
        });
      });
    }

    const builtEdges: Edge[] = edgePairs
      .filter(([src, dst]) => depthMap.has(src) && depthMap.has(dst))
      .map(([src, dst]) => ({
        id: `${src}->${dst}`,
        source: src,
        target: dst,
        animated: (depthMap.get(src) ?? 1) === 0,
        style: {
          stroke: isDark ? "rgba(255,255,255,0.34)" : "rgba(13,13,16,0.32)",
          strokeWidth: 1.5,
        },
        markerEnd: {
          type: MarkerType.ArrowClosed,
          color: isDark ? "rgba(255,255,255,0.45)" : "rgba(13,13,16,0.45)",
        },
      }));

    const totalKnown = Object.keys(bp.file_profiles ?? {}).length;
    const truncated = Math.max(0, totalKnown > MAX_VISIBLE_NODES && depthMap.size >= MAX_VISIBLE_NODES ? totalKnown - depthMap.size : 0);

    return { nodes: builtNodes, edges: builtEdges, truncatedCount: truncated };
  }, [bp, softwarePlan, isDark]);

  if (!bp || nodes.length === 0) {
    return (
      <div
        className={`rounded-3xl border border-dashed p-10 text-center text-xs ${
          isDark ? "border-white/14 text-white/45" : "border-black/14 text-black/45"
        }`}
      >
        No repository import graph is available for this run (literature-only run or no profiled source files).
      </div>
    );
  }

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <h3 className="text-sm font-semibold">Blast-Radius Dependency Graph</h3>
          <span className="font-mono-tech text-[10px] opacity-55">
            {nodes.length} nodes · {edges.length} edges
            {truncatedCount > 0 ? ` · capped at ${MAX_VISIBLE_NODES}` : ""}
          </span>
        </div>

        {blueprints.length > 1 && (
          <div className="flex flex-wrap gap-1.5">
            {blueprints.map((item, idx) => (
              <button
                key={item.repo_url}
                type="button"
                onClick={() => setRepoIdx(idx)}
                className={`rounded-full border px-3 py-1 font-mono-tech text-[10px] cursor-pointer transition ${
                  idx === repoIdx
                    ? isDark
                      ? "border-white/30 bg-white text-[#18191c]"
                      : "border-[#0d0d10] bg-[#0d0d10] text-white"
                    : isDark
                      ? "border-white/12 text-white/60 hover:text-white"
                      : "border-black/12 text-black/60 hover:text-black"
                }`}
              >
                {item.owner}/{item.repo}
              </button>
            ))}
          </div>
        )}
      </div>

      <p className={`text-xs ${isDark ? "text-white/55" : "text-black/55"}`}>
        Click any file node to inspect its AST symbols, line numbers, and imports inside the Evidence Drawer.
      </p>

      <div
        className={`h-[480px] w-full overflow-hidden rounded-3xl border ${
          isDark ? "border-white/12 bg-[#141518]" : "border-black/10 bg-white/80"
        }`}
      >
        <ReactFlow
          nodes={nodes}
          edges={edges}
          fitView
          fitViewOptions={{ padding: 0.2 }}
          onNodeClick={(_evt, node) => {
            const profile = bp.file_profiles?.[node.id];
            if (profile) {
              onSelectEvidence({
                kind: "file",
                repoLabel: `${bp.owner}/${bp.repo}`,
                profile,
                dependents: bp.reverse_import_graph?.[node.id] ?? [],
              });
            } else {
              onSelectEvidence({
                kind: "missing",
                label: node.id,
                detail: "This file appears in the import graph without an attached AST symbol profile.",
              });
            }
          }}
        >
          <Background gap={22} size={1} color={isDark ? "rgba(255,255,255,0.08)" : "rgba(13,13,16,0.08)"} />
          <Controls showInteractive={false} />
          <MiniMap
            pannable
            zoomable
            maskColor={isDark ? "rgba(24,25,28,0.75)" : "rgba(244,244,245,0.75)"}
            nodeColor={isDark ? "rgba(255,255,255,0.28)" : "rgba(13,13,16,0.25)"}
          />
        </ReactFlow>
      </div>
    </div>
  );
}
