export interface GalleryCardSpec {
  id: string;
  index: string;
  title: string;
  subtitle: string;
  metric: string;
  accent: string;
  tag: string;
}

export const GALLERY_CARDS: GalleryCardSpec[] = [
  { id: "profiler", index: "01", title: "Static Repo Profiler", subtitle: "AST symbols, manifests & import graph before AI", metric: "3.27x", accent: "#ff4d1c", tag: "RUST · RAYON" },
  { id: "hybrid-rag", index: "02", title: "Balanced Hybrid RAG", subtitle: "SQLite FTS5 + Chroma RRF with zero paper starvation", metric: "k = 60", accent: "#10b981", tag: "SQLITE · CHROMA" },
  { id: "gap-engine", index: "03", title: "2-Layer Gap Matrix", subtitle: "Deterministic skeleton + grounded LLM semantic gaps", metric: "4 Types", accent: "#f59e0b", tag: "M4 + M5.5" },
  { id: "verifier", index: "04", title: "Grounding Audit", subtitle: "Verifies paths, symbols, URLs & doc citations mechanically", metric: "0–1.0", accent: "#60a5fa", tag: "ANTI-BLUFF" },
  { id: "cache", index: "05", title: "Knowledge Cache", subtitle: "Pre-tokenized RustKnowledgeIndex + blob-SHA delta diff", metric: "30.56x", accent: "#ff4d1c", tag: "PYO3 V2" },
  { id: "workbench", index: "06", title: "0-Token Resilience", subtitle: "4-tier failover ending in an offline Evidence Workbench", metric: "50/50", accent: "#34d399", tag: "PYTEST GREEN" },
];
