import { API_BASE_URL } from "@/lib/api";
import type { TraceEventItem } from "@/types/api";

const TERMINAL_EVENTS = new Set(["run_completed", "run_degraded", "run_failed"]);

export interface StreamRunEventsOptions {
  runId: string;
  afterSeq?: number;
  signal: AbortSignal;
  onEvent: (event: TraceEventItem) => void;
  onError?: (error: Error) => void;
  onDone?: () => void;
}

/**
 * Custom `fetch` ReadableStream SSE reader supporting `?after_seq=` replay,
 * `Last-Event-ID`, clean abort on unmount, and deterministic terminal detection.
 */
export async function streamRunEvents({
  runId,
  afterSeq = 0,
  signal,
  onEvent,
  onError,
  onDone,
}: StreamRunEventsOptions): Promise<void> {
  const url = `${API_BASE_URL}/api/v1/runs/${encodeURIComponent(runId)}/events?after_seq=${afterSeq}`;

  try {
    const res = await fetch(url, {
      method: "GET",
      headers: {
        Accept: "text/event-stream",
        ...(afterSeq > 0 ? { "Last-Event-ID": String(afterSeq) } : {}),
      },
      cache: "no-store",
      signal,
    });

    if (!res.ok || !res.body) {
      throw new Error(`SSE stream failed (${res.status} ${res.statusText})`);
    }

    const reader = res.body.getReader();
    const decoder = new TextDecoder("utf-8");
    let buffer = "";

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;

      buffer += decoder.decode(value, { stream: true });
      const blocks = buffer.split(/\r?\n\r?\n/);
      buffer = blocks.pop() ?? "";

      for (const block of blocks) {
        if (!block.trim() || block.trimStart().startsWith(":")) continue;

        let dataLines: string[] = [];
        let eventName = "";
        for (const rawLine of block.split(/\r?\n/)) {
          if (rawLine.startsWith("event:")) {
            eventName = rawLine.slice(6).trim();
          } else if (rawLine.startsWith("data:")) {
            dataLines.push(rawLine.slice(5).trimStart());
          }
        }
        if (dataLines.length === 0) continue;

        try {
          const parsed = JSON.parse(dataLines.join("\n")) as TraceEventItem;
          onEvent(parsed);
          if (TERMINAL_EVENTS.has(eventName || parsed.event_type)) {
            onDone?.();
            return;
          }
        } catch {
          // Ignore malformed chunk frame without killing the live stream.
        }
      }
    }

    onDone?.();
  } catch (err) {
    if (signal.aborted) return;
    onError?.(err instanceof Error ? err : new Error(String(err)));
  }
}
