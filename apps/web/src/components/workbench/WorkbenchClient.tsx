"use client";

import { BookOpen, Compass, FileCode2, GitFork, ShieldCheck, Sparkles } from "lucide-react";
import { useRouter, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useSecrets } from "@/context/secrets";
import { useTheme } from "@/context/theme";
import {
  API_BASE_URL,
  fetchHealth,
  getRunDetail,
  listRuns,
  resumeRun,
} from "@/lib/api";
import { streamRunEvents } from "@/lib/sse";
import type {
  HealthResponse,
  RunCreatedResponse,
  RunDetailResponse,
  RunSummaryItem,
  TraceEventItem,
} from "@/types/api";
import { BlastRadiusGraph } from "./BlastRadiusGraph";
import { EvidenceDrawer } from "./EvidenceDrawer";
import { GapMatrixTab } from "./GapMatrixTab";
import { HistorySidebar } from "./HistorySidebar";
import { LiveTraceTimeline } from "./LiveTraceTimeline";
import { MarkdownReportTab } from "./MarkdownReportTab";
import { OverviewTab } from "./OverviewTab";
import { ReportTab } from "./ReportTab";
import { SecretsModal } from "./SecretsModal";
import {
  type EvidenceSelection,
  type WorkbenchTab,
  collectBlueprints,
  statusBadgeClasses,
} from "./types";
import { WorkbenchTopBar } from "./WorkbenchTopBar";

const TERMINAL_STATUSES = new Set(["completed", "degraded", "failed"]);

function mergeEvents(existing: TraceEventItem[], incoming: TraceEventItem[]): TraceEventItem[] {
  const bySeq = new Map<number, TraceEventItem>();
  for (const ev of existing) bySeq.set(ev.seq, ev);
  for (const ev of incoming) bySeq.set(ev.seq, ev);
  return Array.from(bySeq.values()).sort((a, b) => a.seq - b.seq);
}

export function WorkbenchClient() {
  const { theme } = useTheme();
  const isDark = theme === "dark";
  const { secrets } = useSecrets();
  const router = useRouter();
  const searchParams = useSearchParams();
  const initialRunParam = searchParams.get("run");

  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [healthError, setHealthError] = useState<string | null>(null);
  const [checkingHealth, setCheckingHealth] = useState(true);

  const [runs, setRuns] = useState<RunSummaryItem[]>([]);
  const [loadingRuns, setLoadingRuns] = useState(true);
  const [runsError, setRunsError] = useState<string | null>(null);

  const [sidebarPane, setSidebarPane] = useState<"composer" | "history">(
    initialRunParam ? "history" : "composer",
  );
  const [activeRunId, setActiveRunId] = useState<string | null>(initialRunParam);
  const [activeRun, setActiveRun] = useState<RunDetailResponse | null>(null);
  const [events, setEvents] = useState<TraceEventItem[]>([]);
  const [streaming, setStreaming] = useState(false);
  const [streamError, setStreamError] = useState<string | null>(null);
  const [resuming, setResuming] = useState(false);

  const [activeTab, setActiveTab] = useState<WorkbenchTab>("overview");
  const [evidenceSelection, setEvidenceSelection] = useState<EvidenceSelection | null>(null);
  const [secretsOpen, setSecretsOpen] = useState(false);

  const streamAbortRef = useRef<AbortController | null>(null);

  const checkHealth = useCallback(() => {
    setCheckingHealth(true);
    fetchHealth()
      .then((data) => {
        setHealth(data);
        setHealthError(null);
      })
      .catch((err) => {
        setHealth(null);
        setHealthError(err instanceof Error ? err.message : "Backend offline");
      })
      .finally(() => setCheckingHealth(false));
  }, []);

  const refreshRuns = useCallback(() => {
    setLoadingRuns(true);
    listRuns(30, 0)
      .then((res) => {
        setRuns(res.items);
        setRunsError(null);
      })
      .catch((err) => {
        setRunsError(err instanceof Error ? err.message : "Could not load run history");
      })
      .finally(() => setLoadingRuns(false));
  }, []);

  useEffect(() => {
    checkHealth();
    refreshRuns();
  }, [checkHealth, refreshRuns]);

  const stopStream = useCallback(() => {
    streamAbortRef.current?.abort();
    streamAbortRef.current = null;
    setStreaming(false);
  }, []);

  const startStreamForRun = useCallback(
    (runId: string, afterSeq: number) => {
      stopStream();
      const controller = new AbortController();
      streamAbortRef.current = controller;
      setStreaming(true);
      setStreamError(null);

      streamRunEvents({
        runId,
        afterSeq,
        signal: controller.signal,
        onEvent: (ev) => {
          setEvents((prev) => mergeEvents(prev, [ev]));
        },
        onError: (err) => {
          setStreamError(err.message);
          setStreaming(false);
        },
        onDone: () => {
          setStreaming(false);
          // Reload full persisted artifact, grounding score, and run summary once terminal
          getRunDetail(runId)
            .then((detail) => {
              setActiveRun(detail);
              setEvents((prev) => mergeEvents(prev, detail.events));
            })
            .catch(() => {
              // Keep streamed events visible even if reload briefly fails.
            })
            .finally(() => refreshRuns());
        },
      });
    },
    [stopStream, refreshRuns],
  );

  const loadRun = useCallback(
    async (runId: string, updateUrl = true) => {
      stopStream();
      setActiveRunId(runId);
      setEvidenceSelection(null);
      setStreamError(null);
      if (updateUrl) {
        router.replace(`/workbench?run=${encodeURIComponent(runId)}`, { scroll: false });
      }
      try {
        const detail = await getRunDetail(runId);
        setActiveRun(detail);
        setEvents(detail.events ?? []);
        if (!TERMINAL_STATUSES.has(detail.status)) {
          const maxSeq = detail.events.reduce((m, e) => Math.max(m, e.seq), 0);
          startStreamForRun(runId, maxSeq);
        }
      } catch (err) {
        setStreamError(err instanceof Error ? err.message : "Failed to load run details.");
      }
    },
    [router, stopStream, startStreamForRun],
  );

  useEffect(() => {
    if (initialRunParam) {
      void loadRun(initialRunParam, false);
    }
    return () => stopStream();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const handleRunCreated = useCallback(
    (created: RunCreatedResponse) => {
      setActiveRunId(created.run_id);
      setActiveRun({
        id: created.run_id,
        mode: created.mode,
        status: created.status,
        query: "Starting pipeline…",
        is_private_repo: false,
        response_language: "English",
        created_at: new Date().toISOString(),
        updated_at: new Date().toISOString(),
        sources: [],
        events: [],
        artifact: null,
      });
      setEvents([]);
      setActiveTab("overview");
      setEvidenceSelection(null);
      setSidebarPane("history");
      router.replace(`/workbench?run=${encodeURIComponent(created.run_id)}`, { scroll: false });
      refreshRuns();
      startStreamForRun(created.run_id, 0);
      // Fetch initial run metadata right away (query, flags) without interrupting stream
      getRunDetail(created.run_id)
        .then((detail) => {
          setActiveRun(detail);
          setEvents((prev) => mergeEvents(prev, detail.events));
        })
        .catch(() => {});
    },
    [router, refreshRuns, startStreamForRun],
  );

  const handleResume = useCallback(async () => {
    if (!activeRunId) return;
    setResuming(true);
    setStreamError(null);
    try {
      await resumeRun(activeRunId, secrets);
      const maxSeq = events.reduce((m, e) => Math.max(m, e.seq), 0);
      startStreamForRun(activeRunId, maxSeq);
      refreshRuns();
    } catch (err) {
      setStreamError(err instanceof Error ? err.message : "Failed to resume run.");
    } finally {
      setResuming(false);
    }
  }, [activeRunId, secrets, events, startStreamForRun, refreshRuns]);

  const handleNewRun = useCallback(() => {
    stopStream();
    setActiveRunId(null);
    setActiveRun(null);
    setEvents([]);
    setEvidenceSelection(null);
    setStreamError(null);
    setSidebarPane("composer");
    router.replace("/workbench", { scroll: false });
  }, [router, stopStream]);

  const deliverable = activeRun?.artifact?.deliverable ?? null;
  const blueprints = useMemo(() => collectBlueprints(deliverable), [deliverable]);
  const evidence = deliverable?.evidence ?? [];

  const tabs: Array<{ id: WorkbenchTab; label: string; Icon: React.ComponentType<{ className?: string }>; badge?: string }> = [
    { id: "overview", label: "Grounding & Audit", Icon: ShieldCheck },
    {
      id: "gaps",
      label: "Gap Matrix",
      Icon: Sparkles,
      badge: deliverable?.gap_report ? String(deliverable.gap_report.gaps.length) : undefined,
    },
    {
      id: "report",
      label: activeRun?.mode === "literature" ? "Literature" : "Plan & Report",
      Icon: BookOpen,
    },
    {
      id: "graph",
      label: "Blast Radius",
      Icon: GitFork,
      badge: blueprints.length > 0 ? String(blueprints.length) : undefined,
    },
    { id: "markdown", label: "Markdown", Icon: FileCode2 },
  ];

  return (
    <div
      className={`min-h-screen transition-colors duration-300 ${
        isDark ? "bg-[#18191c] text-white" : "bg-[#f4f4f5] text-[#0d0d10]"
      }`}
    >
      <WorkbenchTopBar
        isDark={isDark}
        health={health}
        healthError={healthError}
        checkingHealth={checkingHealth}
        onRefreshHealth={checkHealth}
        onOpenSecrets={() => setSecretsOpen(true)}
        onNewRun={handleNewRun}
      />

      <div className="grid grid-cols-1 lg:grid-cols-[360px_minmax(0,1fr)] min-h-[calc(100vh-3.5rem)]">
        <HistorySidebar
          isDark={isDark}
          pane={sidebarPane}
          onPaneChange={setSidebarPane}
          runs={runs}
          loadingRuns={loadingRuns}
          runsError={runsError}
          activeRunId={activeRunId}
          onSelectRun={(id) => void loadRun(id)}
          onRefreshRuns={refreshRuns}
          onRunCreated={handleRunCreated}
        />

        <main className="relative overflow-x-clip px-4 sm:px-7 py-6 space-y-5">
          {/* Subtle refracted backdrop orbs behind workbench glass slabs */}
          <div aria-hidden="true" className="pointer-events-none absolute inset-0 overflow-hidden -z-0">
            <div
              className={`absolute left-[10%] top-[8%] h-72 w-72 rounded-full blur-[110px] ${
                isDark ? "bg-sky-400/12" : "bg-sky-400/18"
              }`}
            />
            <div
              className={`absolute right-[8%] top-[28%] h-80 w-80 rounded-full blur-[120px] ${
                isDark ? "bg-emerald-400/10" : "bg-emerald-400/16"
              }`}
            />
          </div>

          <div className="relative z-10 max-w-6xl mx-auto space-y-5">
            {!activeRun ? (
              <div
                className={`rounded-3xl p-8 sm:p-12 text-center space-y-5 ${
                  isDark ? "glass-slab-dark" : "glass-slab-light"
                }`}
              >
                <div
                  className={`mx-auto flex h-14 w-14 items-center justify-center rounded-2xl ${
                    isDark ? "bg-white text-[#18191c]" : "bg-[#0d0d10] text-white"
                  }`}
                >
                  <Compass className="h-7 w-7" strokeWidth={1.8} />
                </div>
                <div className="space-y-2 max-w-xl mx-auto">
                  <h1 className="text-2xl sm:text-3xl font-semibold tracking-[-0.03em]">
                    Launch a verifiable run.
                  </h1>
                  <p className={`text-sm leading-relaxed ${isDark ? "text-white/60" : "text-black/60"}`}>
                    Point PathFinder at up to 3 GitHub repositories, attach PDF/PPTX/TXT papers, or paste a reference URL. Every claim is checked deterministically against real files and chunks — and opens directly in the Proof Drawer.
                  </p>
                </div>

                {!health && !checkingHealth && (
                  <div
                    className={`mx-auto max-w-md rounded-2xl border p-3 text-xs font-mono-tech ${
                      isDark
                        ? "border-amber-400/25 bg-amber-500/10 text-amber-200"
                        : "border-amber-600/25 bg-amber-500/[0.08] text-amber-900"
                    }`}
                  >
                    FastAPI offline at {API_BASE_URL} — start{" "}
                    <code>uvicorn app.main:app --port 8000</code> inside <code>apps/api</code>.
                  </div>
                )}

                <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 text-left max-w-2xl mx-auto pt-2">
                  {[
                    { title: "0-Token Blueprint", desc: "GitHub trees, AST symbols & import graphs via Rust PyO3 v2." },
                    { title: "Click-to-Proof", desc: "Open exact PDF/slide chunks, RRF ranks, and line numbers." },
                    { title: "RAM-Only Keys", desc: "BYOK & GitHub PATs never hit localStorage, cookies, or SQLite." },
                  ].map((item) => (
                    <div
                      key={item.title}
                      className={`rounded-2xl border p-3.5 ${
                        isDark ? "border-white/10 bg-[#141518]/65" : "border-black/8 bg-white/75"
                      }`}
                    >
                      <div className="text-xs font-semibold">{item.title}</div>
                      <p className={`mt-1 text-[11px] leading-relaxed ${isDark ? "text-white/55" : "text-black/55"}`}>
                        {item.desc}
                      </p>
                    </div>
                  ))}
                </div>
              </div>
            ) : (
              <>
                {/* Run header */}
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div className="min-w-0 space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span
                        className={`inline-flex items-center rounded-full border px-2.5 py-0.5 font-mono-tech text-[10px] uppercase tracking-[0.12em] ${statusBadgeClasses(activeRun.status, isDark)}`}
                      >
                        {activeRun.status}
                      </span>
                      <span className="font-mono-tech text-[10px] uppercase tracking-[0.12em] opacity-50">
                        {activeRun.mode} · {activeRun.id.slice(0, 8)}
                      </span>
                    </div>
                    <h1 className="text-lg sm:text-xl font-semibold tracking-tight leading-snug break-words">
                      {activeRun.query}
                    </h1>
                  </div>
                </div>

                {/* Live SSE Trace Timeline */}
                <LiveTraceTimeline
                  isDark={isDark}
                  events={events}
                  status={activeRun.status}
                  streaming={streaming}
                  streamError={streamError}
                  errorMessage={activeRun.error_message}
                  onResume={handleResume}
                  resuming={resuming}
                />

                {/* Deliverable tabs (shown once artifact arrives) */}
                {deliverable ? (
                  <div className="space-y-4">
                    <div
                      role="tablist"
                      aria-label="Run deliverable views"
                      className={`flex flex-wrap items-center gap-1.5 rounded-2xl border p-1.5 ${
                        isDark ? "border-white/10 bg-[#141518]/80" : "border-black/10 bg-white/75"
                      }`}
                    >
                      {tabs.map(({ id, label, Icon, badge }) => {
                        const active = activeTab === id;
                        return (
                          <button
                            key={id}
                            type="button"
                            role="tab"
                            aria-selected={active}
                            onClick={() => setActiveTab(id)}
                            className={`inline-flex items-center gap-1.5 rounded-xl px-3.5 py-2 text-xs font-medium transition cursor-pointer ${
                              active
                                ? isDark
                                  ? "bg-white text-[#18191c] shadow-sm"
                                  : "bg-[#0d0d10] text-white shadow-sm"
                                : isDark
                                  ? "text-white/60 hover:text-white hover:bg-white/[0.06]"
                                  : "text-black/60 hover:text-black hover:bg-black/[0.04]"
                            }`}
                          >
                            <Icon className="h-3.5 w-3.5" />
                            <span>{label}</span>
                            {badge && (
                              <span
                                className={`rounded-full px-1.5 py-0.5 font-mono-tech text-[9px] tabular-nums ${
                                  active
                                    ? isDark
                                      ? "bg-[#18191c]/15"
                                      : "bg-white/20"
                                    : isDark
                                      ? "bg-white/10"
                                      : "bg-black/[0.08]"
                                }`}
                              >
                                {badge}
                              </span>
                            )}
                          </button>
                        );
                      })}
                    </div>

                    {activeTab === "overview" && (
                      <OverviewTab
                        isDark={isDark}
                        runId={activeRun.id}
                        deliverable={deliverable}
                        blueprints={blueprints}
                        onSelectEvidence={setEvidenceSelection}
                      />
                    )}
                    {activeTab === "gaps" &&
                      (deliverable.gap_report ? (
                        <GapMatrixTab
                          isDark={isDark}
                          gapReport={deliverable.gap_report}
                          evidence={evidence}
                          blueprints={blueprints}
                          onSelectEvidence={setEvidenceSelection}
                        />
                      ) : (
                        <div
                          className={`rounded-3xl border border-dashed p-10 text-center text-xs ${
                            isDark ? "border-white/14 text-white/45" : "border-black/14 text-black/45"
                          }`}
                        >
                          No Gap Matrix generated for this run.
                        </div>
                      ))}
                    {activeTab === "report" && (
                      <ReportTab
                        isDark={isDark}
                        softwarePlan={deliverable.software_plan}
                        literatureReport={deliverable.literature_report}
                        blueprints={blueprints}
                        onSelectEvidence={setEvidenceSelection}
                      />
                    )}
                    {activeTab === "graph" && (
                      <BlastRadiusGraph
                        isDark={isDark}
                        blueprints={blueprints}
                        softwarePlan={deliverable.software_plan}
                        onSelectEvidence={setEvidenceSelection}
                      />
                    )}
                    {activeTab === "markdown" && (
                      <MarkdownReportTab
                        isDark={isDark}
                        markdown={activeRun.artifact?.markdown_report ?? ""}
                      />
                    )}
                  </div>
                ) : (
                  (activeRun.status === "queued" || activeRun.status === "running" || streaming) && (
                    <div
                      className={`rounded-3xl p-8 text-center text-xs font-mono-tech ${
                        isDark ? "glass-slab-dark text-white/55" : "glass-slab-light text-black/55"
                      }`}
                    >
                      Pipeline running — deliverables and Grounding Audit will appear here automatically on completion.
                    </div>
                  )
                )}
              </>
            )}
          </div>
        </main>
      </div>

      <EvidenceDrawer
        isDark={isDark}
        selection={evidenceSelection}
        blueprints={blueprints}
        onClose={() => setEvidenceSelection(null)}
        onSelect={setEvidenceSelection}
      />

      <SecretsModal
        open={secretsOpen}
        onClose={() => setSecretsOpen(false)}
        isDark={isDark}
      />
    </div>
  );
}
