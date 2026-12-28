"use client";

import { createContext, useContext, useMemo, useState, type ReactNode } from "react";
import type { EphemeralSecrets } from "@/types/api";

interface SecretsContextValue {
  secrets: EphemeralSecrets;
  setSecrets: (next: Partial<EphemeralSecrets>) => void;
  clearSecrets: () => void;
  hasByok: boolean;
  hasGithubToken: boolean;
}

const EMPTY_SECRETS: EphemeralSecrets = {
  llmApiKey: "",
  llmProvider: "",
  githubToken: "",
};

const SecretsContext = createContext<SecretsContextValue | null>(null);

/**
 * Strictly RAM-only React memory store for user BYOK keys and GitHub PATs.
 * Mirrors the FastAPI backend's ContextVar invariant: never touches localStorage,
 * sessionStorage, cookies, or URLs. Refreshing the tab clears all secrets.
 */
export function SecretsProvider({ children }: { children: ReactNode }) {
  const [secrets, setSecretsState] = useState<EphemeralSecrets>(EMPTY_SECRETS);

  const value = useMemo<SecretsContextValue>(
    () => ({
      secrets,
      setSecrets: (next) => setSecretsState((prev) => ({ ...prev, ...next })),
      clearSecrets: () => setSecretsState(EMPTY_SECRETS),
      hasByok: Boolean(secrets.llmApiKey.trim()),
      hasGithubToken: Boolean(secrets.githubToken.trim()),
    }),
    [secrets],
  );

  return <SecretsContext.Provider value={value}>{children}</SecretsContext.Provider>;
}

export function useSecrets(): SecretsContextValue {
  const ctx = useContext(SecretsContext);
  if (!ctx) throw new Error("useSecrets must be used inside <SecretsProvider />");
  return ctx;
}
