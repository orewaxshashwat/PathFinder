import type {
  EphemeralSecrets,
  HealthResponse,
  RunCreatedResponse,
  RunCreateRequest,
  RunDetailResponse,
  RunListResponse,
  RunMode,
} from "@/types/api";

export const API_BASE_URL = (
  process.env.NEXT_PUBLIC_API_BASE_URL || "http://localhost:8000"
).replace(/\/+$/, "");

function buildSecretHeaders(secrets?: Partial<EphemeralSecrets>): HeadersInit {
  const headers: Record<string, string> = {};
  if (secrets?.llmApiKey?.trim()) {
    headers["X-LLM-Api-Key"] = secrets.llmApiKey.trim();
  }
  if (secrets?.llmProvider?.trim()) {
    headers["X-LLM-Provider"] = secrets.llmProvider.trim();
  }
  if (secrets?.githubToken?.trim()) {
    headers["X-GitHub-Token"] = secrets.githubToken.trim();
  }
  return headers;
}

async function parseErrorMessage(res: Response): Promise<string> {
  try {
    const data = await res.json();
    if (typeof data?.detail === "string") return data.detail;
    if (Array.isArray(data?.detail) && data.detail[0]?.msg) return String(data.detail[0].msg);
  } catch {
    // Fallback to HTTP status text below.
  }
  return `${res.status} ${res.statusText || "Request failed"}`;
}

export async function fetchHealth(signal?: AbortSignal): Promise<HealthResponse> {
  const res = await fetch(`${API_BASE_URL}/health`, { cache: "no-store", signal });
  if (!res.ok) throw new Error(await parseErrorMessage(res));
  return res.json();
}

export async function listRuns(limit = 20, offset = 0, signal?: AbortSignal): Promise<RunListResponse> {
  const res = await fetch(`${API_BASE_URL}/api/v1/runs?limit=${limit}&offset=${offset}`, {
    cache: "no-store",
    signal,
  });
  if (!res.ok) throw new Error(await parseErrorMessage(res));
  return res.json();
}

export async function getRunDetail(runId: string, signal?: AbortSignal): Promise<RunDetailResponse> {
  const res = await fetch(`${API_BASE_URL}/api/v1/runs/${encodeURIComponent(runId)}`, {
    cache: "no-store",
    signal,
  });
  if (!res.ok) throw new Error(await parseErrorMessage(res));
  return res.json();
}

export async function createRunJson(
  payload: RunCreateRequest,
  secrets?: Partial<EphemeralSecrets>,
): Promise<RunCreatedResponse> {
  const res = await fetch(`${API_BASE_URL}/api/v1/runs`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...buildSecretHeaders(secrets),
    },
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new Error(await parseErrorMessage(res));
  return res.json();
}

export async function createRunUpload(
  params: {
    query: string;
    mode: RunMode;
    responseLanguage?: string;
    repoUrls?: string[];
    docUrl?: string;
    isPrivateRepo?: boolean;
    forceRefresh?: boolean;
    files: File[];
  },
  secrets?: Partial<EphemeralSecrets>,
): Promise<RunCreatedResponse> {
  const form = new FormData();
  form.append("query", params.query);
  form.append("mode", params.mode);
  form.append("response_language", params.responseLanguage || "English");
  if (params.repoUrls && params.repoUrls.length > 0) {
    form.append("repo_urls", params.repoUrls.join(","));
  }
  if (params.docUrl?.trim()) {
    form.append("doc_url", params.docUrl.trim());
  }
  form.append("is_private_repo", String(Boolean(params.isPrivateRepo)));
  form.append("force_refresh", String(Boolean(params.forceRefresh)));
  for (const file of params.files) {
    form.append("files", file);
  }

  const res = await fetch(`${API_BASE_URL}/api/v1/runs/upload`, {
    method: "POST",
    headers: buildSecretHeaders(secrets),
    body: form,
  });
  if (!res.ok) throw new Error(await parseErrorMessage(res));
  return res.json();
}

export async function resumeRun(
  runId: string,
  secrets?: Partial<EphemeralSecrets>,
): Promise<RunCreatedResponse> {
  const res = await fetch(`${API_BASE_URL}/api/v1/runs/${encodeURIComponent(runId)}/resume`, {
    method: "POST",
    headers: buildSecretHeaders(secrets),
  });
  if (!res.ok) throw new Error(await parseErrorMessage(res));
  return res.json();
}

export function getExportPdfUrl(runId: string): string {
  return `${API_BASE_URL}/api/v1/runs/${encodeURIComponent(runId)}/export/pdf`;
}

export function getExportBibtexUrl(runId: string): string {
  return `${API_BASE_URL}/api/v1/runs/${encodeURIComponent(runId)}/export/bibtex`;
}
