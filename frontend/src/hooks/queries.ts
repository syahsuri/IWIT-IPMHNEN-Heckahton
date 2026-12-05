import { keepPreviousData, useQuery, useQueryClient, type QueryClient } from "@tanstack/react-query";
import { useCallback } from "react";

import { useDebouncedValue } from "@/hooks/useDebouncedValue";
import { api } from "@/services/api";

export const queryKeys = {
  health: ["health"] as const,
  dashboard: ["dashboard"] as const,
  systemInfo: ["system", "info"] as const,
  team: ["team"] as const,
  facets: ["candidates", "facets"] as const,
  candidates: (params: string) => ["candidates", "list", params] as const,
  candidate: (id: string) => ["candidate", id] as const,
  sources: (params: string) => ["sources", params] as const,
  activity: (params: string) => ["activity", params] as const,
  urlCheck: (url: string) => ["url-check", url] as const,
  aiStatus: ["ai", "status"] as const,
  intel: (id: string) => ["candidate", id, "intel"] as const,
  autoJobs: ["auto", "jobs"] as const,
  autoSeeds: ["auto", "seeds"] as const,
  autoSources: ["auto", "sources"] as const,
  cases: ["cases", "list"] as const,
  case: (id: string) => ["case", id] as const,
  itemCodes: ["cases", "item-codes"] as const,
  teamProfile: ["cases", "profile"] as const,
  teamScore: ["cases", "team-score"] as const,
  submissionLog: (caseId?: string) => ["submission-log", caseId ?? "all"] as const,
  signals: (candidateId: string) => ["candidate", candidateId, "signals"] as const,
};

export function useHealth() {
  return useQuery({ queryKey: queryKeys.health, queryFn: api.health, refetchInterval: 30_000, retry: false });
}

export function useDashboard() {
  return useQuery({
    queryKey: queryKeys.dashboard,
    queryFn: api.dashboard,
    refetchInterval: 30_000,
    placeholderData: keepPreviousData,
  });
}

export function useSystemInfo() {
  return useQuery({ queryKey: queryKeys.systemInfo, queryFn: api.systemInfo, staleTime: 5 * 60_000 });
}

export function useTeam() {
  return useQuery({ queryKey: queryKeys.team, queryFn: api.team.list });
}

/** Timezone used by the backend for naive timestamps (falls back to the browser's). */
export function useDisplayTimeZone(): string | undefined {
  return useSystemInfo().data?.timezone;
}

export function useCandidates(params: URLSearchParams) {
  const key = params.toString();
  return useQuery({
    queryKey: queryKeys.candidates(key),
    queryFn: () => api.candidates.list(new URLSearchParams(key)),
    placeholderData: keepPreviousData,
  });
}

export function useCandidate(id: string) {
  return useQuery({ queryKey: queryKeys.candidate(id), queryFn: () => api.candidates.get(id) });
}

export function useFacets() {
  return useQuery({ queryKey: queryKeys.facets, queryFn: api.candidates.facets, staleTime: 30_000 });
}

export function useSubmissions(params: URLSearchParams) {
  const key = params.toString();
  return useQuery({
    queryKey: ["submissions", "list", key],
    queryFn: () => api.submissions.list(new URLSearchParams(key)),
    placeholderData: keepPreviousData,
  });
}

export function useScore() {
  return useQuery({ queryKey: ["submissions", "score"], queryFn: api.submissions.score, refetchInterval: 30_000 });
}

export function useSources(params: URLSearchParams) {
  const key = params.toString();
  return useQuery({
    queryKey: queryKeys.sources(key),
    queryFn: () => api.sources.list(new URLSearchParams(key)),
    placeholderData: keepPreviousData,
  });
}

export function useActivity(params: URLSearchParams) {
  const key = params.toString();
  return useQuery({ queryKey: queryKeys.activity(key), queryFn: () => api.activity.list(new URLSearchParams(key)) });
}

/** Debounced competition-URL normalization + internal duplicate lookup. */
export function useUrlCheck(url: string, delay = 400) {
  const debounced = useDebouncedValue(url.trim(), delay);
  return useQuery({
    queryKey: queryKeys.urlCheck(debounced),
    queryFn: () => api.urls.check(debounced),
    enabled: debounced.length > 0,
    staleTime: 10_000,
  });
}

/** Refresh everything derived from research data after a write. */
export function invalidateResearchData(client: QueryClient) {
  for (const key of [["candidates"], ["candidate"], ["submissions"], ["dashboard"], ["team"], ["activity"], ["url-check"]]) {
    void client.invalidateQueries({ queryKey: key });
  }
}

export function useInvalidateResearchData() {
  const client = useQueryClient();
  return useCallback(() => invalidateResearchData(client), [client]);
}

export function useAIStatus() {
  return useQuery({ queryKey: queryKeys.aiStatus, queryFn: api.intel.aiStatus, staleTime: 60_000 });
}

/** Latest site snapshot and AI assessment of a candidate. */
export function useIntel(id: string) {
  return useQuery({ queryKey: queryKeys.intel(id), queryFn: () => api.intel.get(id) });
}

/** Auto-discovery jobs; polls every 2 s while one is running. */
export function useAutoJobs() {
  return useQuery({
    queryKey: queryKeys.autoJobs,
    queryFn: api.auto.jobs,
    refetchInterval: (query) => (query.state.data?.some((j) => j.status === "running" || j.status === "stopping") ? 2_000 : false),
  });
}

export function useAutoSeeds() {
  return useQuery({ queryKey: queryKeys.autoSeeds, queryFn: () => api.auto.seeds(30) });
}

export function useSourceStats() {
  return useQuery({ queryKey: queryKeys.autoSources, queryFn: api.auto.sources });
}

export function useCases() {
  return useQuery({ queryKey: queryKeys.cases, queryFn: api.cases.list });
}

export function useCase(id: string) {
  return useQuery({ queryKey: queryKeys.case(id), queryFn: () => api.cases.get(id) });
}

export function useCaseCluster(id: string) {
  return useQuery({ queryKey: [...queryKeys.case(id), "cluster"], queryFn: () => api.cases.cluster(id) });
}

export function useCaseScore(id: string) {
  return useQuery({ queryKey: [...queryKeys.case(id), "score"], queryFn: () => api.cases.score(id) });
}

export function useDossiers(id: string) {
  return useQuery({ queryKey: [...queryKeys.case(id), "dossiers"], queryFn: () => api.cases.dossiers(id) });
}

export function useCaseHistory(id: string) {
  return useQuery({ queryKey: [...queryKeys.case(id), "history"], queryFn: () => api.cases.history(id) });
}

/** The official item-code catalog never changes while the app runs. */
export function useItemCodes() {
  return useQuery({ queryKey: queryKeys.itemCodes, queryFn: api.cases.itemCodes, staleTime: Infinity });
}

export function useTeamProfile() {
  return useQuery({ queryKey: queryKeys.teamProfile, queryFn: api.cases.profile });
}

export function useTeamScore() {
  return useQuery({ queryKey: queryKeys.teamScore, queryFn: api.cases.teamScore });
}

/** Submission log + team status; refreshes every 15 s while a cooldown runs. */
export function useSubmissionLog(caseId?: string) {
  return useQuery({
    queryKey: queryKeys.submissionLog(caseId),
    queryFn: () => api.submissionLog.list(caseId),
    refetchInterval: (query) => ((query.state.data?.status.cooldown_remaining_seconds ?? 0) > 0 ? 15_000 : false),
  });
}

/** Collected signals of a candidate; a 404 means "not collected yet" and is shown as empty. */
export function useSignals(candidateId: string | null | undefined) {
  return useQuery({
    queryKey: queryKeys.signals(candidateId ?? ""),
    queryFn: () => api.signals.get(candidateId as string),
    enabled: Boolean(candidateId),
    retry: false,
  });
}

export function useAbuseTargets(caseId: string) {
  return useQuery({ queryKey: [...queryKeys.case(caseId), "abuse-targets"], queryFn: () => api.abuse.targets(caseId) });
}

export function useAbuseReports(caseId: string) {
  return useQuery({ queryKey: [...queryKeys.case(caseId), "abuse"], queryFn: () => api.abuse.list(caseId) });
}

export function useCaseEffects(caseId: string) {
  return useQuery({ queryKey: [...queryKeys.case(caseId), "effects"], queryFn: () => api.effects.get(caseId) });
}

/** Refresh every case-derived query after a write. */
export function useInvalidateCases() {
  const client = useQueryClient();
  return useCallback(() => {
    for (const key of [["cases"], ["case"], ["submission-log"], ["activity"]]) void client.invalidateQueries({ queryKey: key });
  }, [client]);
}
