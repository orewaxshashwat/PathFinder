import type {
  CacheDecisionStatus,
  Deliverable,
  EvidenceChunk,
  FileProfile,
  RepoBlueprint,
  RunStatus,
} from "@/types/api";

export type WorkbenchTab = "overview" | "gaps" | "report" | "graph" | "markdown";

export type EvidenceSelection =
  | { kind: "chunk"; chunk: EvidenceChunk }
  | { kind: "chunks"; title: string; chunks: EvidenceChunk[] }
  | { kind: "file"; repoLabel: string; profile: FileProfile; dependents: string[] }
  | { kind: "missing"; label: string; detail: string };

export const MAX_REPOS_PER_RUN = 3;
export const MAX_UPLOAD_BYTES = 20 * 1024 * 1024;
export const ALLOWED_EXTENSIONS = [".pdf", ".txt", ".pptx"] as const;

/** Validate external links strictly so untrusted URLs (e.g. javascript:) never enter href. */
export function safeHref(raw?: string | null): string | null {
  if (!raw) return null;
  try {
    const parsed = new URL(raw.trim());
    if (parsed.protocol === "https:" || parsed.protocol === "http:") {
      return parsed.href;
    }
    return null;
  } catch {
    return null;
  }
}

export function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export function formatRelativeTime(iso?: string | null): string {
  if (!iso) return "";
  const time = Date.parse(iso);
  if (Number.isNaN(time)) return "";
  const diffSec = Math.max(0, Math.floor((Date.now() - time) / 1000));
  if (diffSec < 60) return `${diffSec}s ago`;
  const diffMin = Math.floor(diffSec / 60);
  if (diffMin < 60) return `${diffMin}m ago`;
  const diffHr = Math.floor(diffMin / 60);
  if (diffHr < 24) return `${diffHr}h ago`;
  return new Date(time).toLocaleDateString();
}

export function shortenPath(filePath: string, max = 38): string {
  if (filePath.length <= max) return filePath;
  const parts = filePath.split("/");
  if (parts.length <= 2) return `…${filePath.slice(-(max - 1))}`;
  return `${parts[0]}/…/${parts.slice(-2).join("/")}`;
}

export function collectBlueprints(deliverable?: Deliverable | null): RepoBlueprint[] {
  if (!deliverable) return [];
  const seen = new Set<string>();
  const out: RepoBlueprint[] = [];
  for (const bp of [...(deliverable.repo_blueprints ?? []), ...(deliverable.repo_blueprint ? [deliverable.repo_blueprint] : [])]) {
    if (!bp || seen.has(bp.repo_url)) continue;
    seen.add(bp.repo_url);
    out.push(bp);
  }
  return out;
}

export function findFileInBlueprints(
  blueprints: RepoBlueprint[],
  targetPath: string,
): { repoLabel: string; profile: FileProfile; dependents: string[] } | null {
  const norm = targetPath.replace(/^\/+/, "");
  for (const bp of blueprints) {
    const exact = bp.file_profiles?.[targetPath] ?? bp.file_profiles?.[norm];
    if (exact) {
      return {
        repoLabel: `${bp.owner}/${bp.repo}`,
        profile: exact,
        dependents: bp.reverse_import_graph?.[exact.path] ?? [],
      };
    }
    const suffixKey = Object.keys(bp.file_profiles ?? {}).find((k) => k.endsWith(`/${norm}`) || k === norm);
    if (suffixKey) {
      const profile = bp.file_profiles[suffixKey];
      return {
        repoLabel: `${bp.owner}/${bp.repo}`,
        profile,
        dependents: bp.reverse_import_graph?.[profile.path] ?? [],
      };
    }
  }
  return null;
}

export function findSymbolInBlueprints(
  blueprints: RepoBlueprint[],
  symbolName: string,
): { repoLabel: string; profile: FileProfile; dependents: string[] } | null {
  for (const bp of blueprints) {
    for (const profile of Object.values(bp.file_profiles ?? {})) {
      if (profile.symbols?.some((s) => s.name === symbolName)) {
        return {
          repoLabel: `${bp.owner}/${bp.repo}`,
          profile,
          dependents: bp.reverse_import_graph?.[profile.path] ?? [],
        };
      }
    }
  }
  return null;
}

export function statusBadgeClasses(status: RunStatus, isDark: boolean): string {
  switch (status) {
    case "completed":
      return isDark
        ? "border-emerald-400/30 bg-emerald-500/15 text-emerald-300"
        : "border-emerald-600/25 bg-emerald-500/10 text-emerald-800";
    case "running":
    case "queued":
      return isDark
        ? "border-sky-400/30 bg-sky-500/15 text-sky-300"
        : "border-sky-600/25 bg-sky-500/10 text-sky-800";
    case "degraded":
      return isDark
        ? "border-amber-400/30 bg-amber-500/15 text-amber-300"
        : "border-amber-600/25 bg-amber-500/10 text-amber-800";
    case "failed":
      return isDark
        ? "border-rose-400/30 bg-rose-500/15 text-rose-300"
        : "border-rose-600/25 bg-rose-500/10 text-rose-800";
  }
}

export function cacheStatusLabel(status: CacheDecisionStatus): string {
  switch (status) {
    case "HIT_EXACT":
      return "Exact Cache Hit";
    case "HIT_REFINE":
      return "Delta Cache Refine";
    case "MISS":
      return "Fresh Run (Miss)";
    case "BYPASSED_PRIVATE":
      return "Bypassed (Private)";
    case "BYPASSED_FORCE_REFRESH":
      return "Bypassed (Force Refresh)";
  }
}
