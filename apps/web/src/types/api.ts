/**
 * Frozen REST & SSE contracts mirrored from `apps/api/app/schemas/` (`v2.0.0-m4` + `m5.5`).
 */

export type RunMode = "codebase" | "literature";
export type RunStatus = "queued" | "running" | "completed" | "degraded" | "failed";
export type GapType = "coverage" | "prerequisite" | "contradiction" | "implementation";
export type GapOrigin = "deterministic" | "llm_verified";
export type Severity = "high" | "medium" | "low";
export type CoverageStatus = "covered" | "assumed" | "missing";
export type CacheDecisionStatus =
  | "HIT_EXACT"
  | "HIT_REFINE"
  | "MISS"
  | "BYPASSED_PRIVATE"
  | "BYPASSED_FORCE_REFRESH";

export interface HealthResponse {
  status: "ok" | "degraded";
  service: string;
  version: string;
  checks: Record<string, boolean>;
  providers: Record<string, boolean>;
}

export interface RunCreateRequest {
  mode: RunMode;
  query: string;
  repo_url?: string | null;
  repo_urls?: string[];
  doc_url?: string | null;
  is_private_repo?: boolean;
  force_refresh?: boolean;
  response_language?: string;
}

export interface RunCreatedResponse {
  run_id: string;
  status: RunStatus;
  mode: RunMode;
  events_url: string;
  run_url: string;
}

export interface TraceEventItem {
  run_id: string;
  seq: number;
  event_type: string;
  node_name?: string | null;
  message: string;
  payload: Record<string, unknown>;
  created_at: string;
}

export interface SourceItem {
  id: string;
  source_type: string;
  title: string;
  uri_or_filename: string;
  sha256?: string | null;
  metadata: Record<string, unknown>;
  created_at: string;
}

export interface BridgeLink {
  title: string;
  url: string;
  snippet: string;
  gap_title: string;
}

export interface ConceptMatrixRow {
  concept: string;
  kind: "technical_concept" | "dependency" | "module" | "testing" | "pattern";
  source_status: Record<string, CoverageStatus>;
}

export interface GapItem {
  title: string;
  gap_type: GapType;
  severity: Severity;
  missing_piece: string;
  affected_sources: string[];
  evidence_refs: string[];
  bridge_action: string;
  search_query: string;
  bridge_links: BridgeLink[];
  origin: GapOrigin;
}

export interface BridgeStep {
  order: number;
  title: string;
  source_or_topic: string;
  rationale: string;
}

export interface GapReport {
  compared_sources: string[];
  concept_matrix: ConceptMatrixRow[];
  gaps: GapItem[];
  bridge_path: BridgeStep[];
  summary: string;
}

export interface TargetChange {
  file_path: string;
  symbols: string[];
  change_summary: string;
  risk: string;
}

export interface SoftwarePlan {
  summary: string;
  target_changes: TargetChange[];
  diff_blueprint: string[];
  test_specs: string[];
  risks: string[];
  blast_radius_files: string[];
}

export interface PaperComparisonRow {
  source: string;
  method_or_focus: string;
  key_assumptions: string;
  strengths_or_metrics: string;
  limitations: string;
}

export interface LiteratureReport {
  executive_summary: string;
  key_findings: string[];
  comparison_table: PaperComparisonRow[];
  open_questions: string[];
  cited_urls: string[];
}

export interface GroundingReport {
  grounding_score: number;
  total_claims: number;
  verified_claims: number;
  verified_paths: string[];
  unverified_paths: string[];
  verified_symbols: string[];
  unverified_symbols: string[];
  verified_urls: string[];
  unverified_urls: string[];
  verified_docs: string[];
  unverified_docs: string[];
  passed_cache_gate: boolean;
  notes: string[];
}

export interface RepoDelta {
  repo_url: string;
  old_commit_sha: string;
  new_commit_sha: string;
  added_files: string[];
  modified_files: string[];
  removed_files: string[];
  has_changes: boolean;
}

export interface KnowledgeCacheDecision {
  status: CacheDecisionStatus;
  cache_key?: string | null;
  similarity_score: number;
  matched_query?: string | null;
  repo_deltas: RepoDelta[];
  reason: string;
}

export interface SymbolInfo {
  name: string;
  kind: "class" | "function" | "async_function" | "method" | "interface" | "type";
  line_start: number;
  line_end?: number | null;
}

export interface FileProfile {
  path: string;
  sha: string;
  language: string;
  line_count: number;
  symbols: SymbolInfo[];
  raw_imports: string[];
  internal_imports: string[];
}

export interface RepoBlueprint {
  repo_url: string;
  owner: string;
  repo: string;
  default_branch: string;
  commit_sha: string;
  tree_sha: string;
  is_private: boolean;
  tree_truncated: boolean;
  profiler_backend: string;
  cache_hit: boolean;
  total_files: number;
  profiled_files: number;
  languages: Record<string, number>;
  manifests: string[];
  dependencies: Record<string, string[]>;
  files: string[];
  file_shas: Record<string, string>;
  file_profiles: Record<string, FileProfile>;
  import_graph: Record<string, string[]>;
  reverse_import_graph: Record<string, string[]>;
}

export interface EvidenceChunk {
  chunk_id: string;
  source_id: string;
  filename: string;
  sha256?: string | null;
  page_or_slide?: number | null;
  title: string;
  citation: string;
  snippet: string;
  content: string;
  rrf_score: number;
  fts_rank?: number | null;
  vector_rank?: number | null;
}

export interface Deliverable {
  contract_version?: string;
  milestone_stage?: string;
  mode?: RunMode;
  intent?: string;
  sub_queries?: string[];
  query?: string;
  repo_url?: string | null;
  repo_urls?: string[];
  doc_url?: string | null;
  response_language?: string;
  private_cache_bypassed?: boolean;
  retrieval_mode?: string;
  repo_blueprint?: RepoBlueprint | null;
  repo_blueprints?: RepoBlueprint[];
  web_sources?: Array<{
    title: string;
    url: string;
    snippet?: string;
    source?: string;
    published_date?: string;
  }>;
  evidence?: EvidenceChunk[];
  uploads?: Array<{
    source_id: string;
    filename: string;
    sha256?: string;
    chroma_collection?: string;
  }>;
  gap_report?: GapReport | null;
  software_plan?: SoftwarePlan | null;
  literature_report?: LiteratureReport | null;
  grounding_report?: GroundingReport | null;
  grounding_score?: number;
  knowledge_cache?: KnowledgeCacheDecision | null;
  provider_used?: string;
  model_used?: string;
  fallback_used?: boolean;
  degraded?: boolean;
  provider_attempts?: Array<Record<string, unknown>>;
}

export interface ArtifactResponse {
  deliverable: Deliverable;
  markdown_report: string;
  pdf_path?: string | null;
  created_at: string;
}

export interface RunSummaryItem {
  id: string;
  mode: RunMode;
  status: RunStatus;
  query: string;
  repo_url?: string | null;
  doc_url?: string | null;
  is_private_repo: boolean;
  response_language: string;
  provider_used?: string | null;
  grounding_score?: number | null;
  created_at: string;
  updated_at: string;
}

export interface RunListResponse {
  items: RunSummaryItem[];
  limit: number;
  offset: number;
}

export interface RunDetailResponse extends RunSummaryItem {
  error_message?: string | null;
  sources: SourceItem[];
  events: TraceEventItem[];
  artifact?: ArtifactResponse | null;
}

/** RAM-only user secrets — never written to localStorage, sessionStorage, cookies, or URLs. */
export interface EphemeralSecrets {
  llmApiKey: string;
  llmProvider: string;
  githubToken: string;
}
