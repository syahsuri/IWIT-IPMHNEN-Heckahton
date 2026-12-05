import { useMutation, useQueryClient } from "@tanstack/react-query";
import { FileSearch, LoaderCircle, Network, Play, Square } from "lucide-react";
import { useEffect, useId, useRef, useState } from "react";
import { Link } from "react-router";

import { DISCOVERY_CATEGORIES } from "@/components/discovery/DiscoveryResults";
import { FormField } from "@/components/FormField";
import { SiteStatusBadge } from "@/components/intel/IntelBadges";
import { OptionSelect } from "@/components/OptionSelect";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";
import { Textarea } from "@/components/ui/textarea";
import { invalidateResearchData, queryKeys, useAIStatus, useAutoJobs, useAutoSeeds, useDisplayTimeZone, useSourceStats } from "@/hooks/queries";
import { errorMessage } from "@/lib/errors";
import { formatTime } from "@/lib/format";
import { cn } from "@/lib/utils";
import { api, type ApiError } from "@/services/api";
import type { AutoJob, AutoJobKind, AutoJobProgress, CrtshJobInput, SnowballJobInput } from "@/types/api";

export const KEYWORDS_STORAGE_KEY = "iwit.auto.keywords";
export const DEFAULT_KEYWORDS = ["maxwin", "gacor", "slot-gacor", "situs-slot", "rtp-live", "togel", "link-alternatif", "gates-of-olympus"];
/** Words that match far too many unrelated certificates on their own (kept in step with the backend). */
export const GENERIC_KEYWORDS = new Set([
  "play", "bonus", "member", "deposit", "agen", "anti", "gates", "pragmatic", "referral", "daftar", "situs",
  "game", "games", "login", "link", "online", "promo", "win", "best", "free", "vip", "club", "king", "star",
]);
const KEYWORD_RE = /^[a-z0-9-]{4,40}$/;
export const REVIEW_LINK = "/candidates?site_status=Live&site_status=Redirected&sort=ai_confidence&order=desc";

const KIND_LABEL: Record<AutoJobKind, string> = { crtsh: "crt.sh batch", snowball: "Snowball" };

const isActive = (job: AutoJob) => job.status === "running" || job.status === "stopping";

export function parseKeywords(text: string): { keywords: string[]; invalid: string[] } {
  const words = [...new Set(text.toLowerCase().split(/[\s,;]+/).filter(Boolean))];
  return { keywords: words.filter((w) => KEYWORD_RE.test(w)), invalid: words.filter((w) => !KEYWORD_RE.test(w)) };
}

function loadKeywords(): string {
  try {
    return localStorage.getItem(KEYWORDS_STORAGE_KEY) ?? DEFAULT_KEYWORDS.join("\n");
  } catch {
    return DEFAULT_KEYWORDS.join("\n");
  }
}

export function AutoDiscovery() {
  const client = useQueryClient();
  const { data: jobs = [] } = useAutoJobs();
  const running = new Set(jobs.filter(isActive).map((j) => j.kind));

  // When a job finishes, refresh everything it wrote.
  const activeIds = jobs.filter(isActive).map((j) => j.id).join(",");
  const previous = useRef(activeIds);
  useEffect(() => {
    const before = previous.current.split(",").filter(Boolean);
    previous.current = activeIds;
    if (before.some((id) => !activeIds.split(",").includes(id))) {
      invalidateResearchData(client);
      void client.invalidateQueries({ queryKey: queryKeys.autoSeeds });
      void client.invalidateQueries({ queryKey: queryKeys.autoSources });
    }
  }, [activeIds, client]);

  return (
    <div className="space-y-4">
      <p className="rounded-lg border bg-card px-4 py-3 text-sm text-muted-foreground">
        Runs in the background on the server. Every new domain&apos;s front page is checked once (passively) and, if the AI is
        configured, assessed <strong>before</strong> anything is recorded. Only sites that answer and show at least two gambling words in
        the page body (host names do not count), or that the AI rates likely illegal, become candidates. Dead, parked and unrelated sites
        are listed under &quot;Rejected&quot; in the run, because reporting them costs points. At most 2 hosts per domain per run. Review the
        results, then submit on the official platform yourself.
      </p>
      <div className="grid gap-4 lg:grid-cols-2">
        <CrtshCard busy={running.has("crtsh")} />
        <SnowballCard busy={running.has("snowball")} />
      </div>
      <JobsPanel jobs={jobs} />
      <SourceTable />
    </div>
  );
}

function useStart<T>(start: (body: T) => Promise<AutoJob>) {
  const client = useQueryClient();
  return useMutation<AutoJob, ApiError, T>({
    mutationFn: start,
    onSuccess: (job) => {
      client.setQueryData<AutoJob[]>(queryKeys.autoJobs, (old = []) => [job, ...old.filter((j) => j.id !== job.id)]);
      void client.invalidateQueries({ queryKey: queryKeys.autoJobs });
    },
  });
}

/** The AI toggle of a source; returns whether the run will actually be AI-assessed. */
function useAiToggle(): [boolean, (value: boolean) => void, boolean] {
  const { data: ai } = useAIStatus();
  const [wanted, setWanted] = useState(true);
  const configured = !!ai?.configured;
  return [wanted && configured, setWanted, configured];
}

function AiSwitch({ id, checked, configured, onChange }: { id: string; checked: boolean; configured: boolean; onChange: (value: boolean) => void }) {
  return (
    <div className="flex items-center gap-2">
      <Switch id={id} checked={checked} disabled={!configured} onCheckedChange={onChange} />
      <Label htmlFor={id} className="text-sm font-normal">
        AI-assess new candidates{configured ? "" : " (AI not configured)"}
      </Label>
    </div>
  );
}

function CrtshCard({ busy }: { busy: boolean }) {
  const id = useId();
  const [text, setText] = useState(loadKeywords);
  const [days, setDays] = useState("30");
  const [maxPer, setMaxPer] = useState("50");
  const [category, setCategory] = useState("Judi Online");
  const [assess, setAssess, aiConfigured] = useAiToggle();
  const start = useStart<CrtshJobInput>(api.auto.startCrtsh);
  const { keywords, invalid } = parseKeywords(text);
  const generic = keywords.filter((k) => GENERIC_KEYWORDS.has(k));
  const max = Number(maxPer);
  const valid = keywords.length > 0 && keywords.length <= 30 && invalid.length === 0 && max >= 1 && max <= 500;

  useEffect(() => {
    try {
      localStorage.setItem(KEYWORDS_STORAGE_KEY, text);
    } catch {
      /* storage unavailable */
    }
  }, [text]);

  return (
    <section aria-labelledby={`${id}-title`} className="flex flex-col rounded-xl border bg-card p-4 shadow-xs">
      <h2 id={`${id}-title`} className="flex items-center gap-2 font-medium">
        <FileSearch className="size-4 text-primary" aria-hidden /> crt.sh batch
      </h2>
      <p className="mb-3 text-sm text-muted-foreground">
        Looks every keyword up in public certificate logs: fresh mirror domains, without touching any site until the check.
      </p>
      <FormField
        id={`${id}-kw`}
        label="Keywords"
        hint={`One per line (or comma-separated), 4–40 letters/digits/hyphens, at most 30. ${keywords.length} keyword(s); a 5 s pause between them.`}
        error={invalid.length ? `Not usable: ${invalid.join(", ")}` : undefined}
      >
        <Textarea id={`${id}-kw`} rows={5} value={text} onChange={(e) => setText(e.target.value)} className="font-mono text-xs" />
      </FormField>
      {generic.length > 0 && (
        <p className="mt-1 text-xs text-[#9a6700] dark:text-[#f2a600]">
          Generic word{generic.length > 1 ? "s" : ""}: {generic.join(", ")}. Expect many unrelated domains; prefer specific terms such as
          slot-{generic[0]} or a hyphenated game name (gates-of-olympus).
        </p>
      )}
      <div className="mt-3 grid gap-3 sm:grid-cols-3">
        <FormField id={`${id}-days`} label="Issued within">
          <OptionSelect
            id={`${id}-days`}
            ariaLabel="Issued within"
            value={days}
            onValueChange={setDays}
            options={[
              { value: "7", label: "7 days" },
              { value: "30", label: "30 days" },
              { value: "90", label: "90 days" },
            ]}
          />
        </FormField>
        <FormField id={`${id}-max`} label="Max per keyword">
          <Input id={`${id}-max`} type="number" min={1} max={500} value={maxPer} onChange={(e) => setMaxPer(e.target.value)} />
        </FormField>
        <FormField id={`${id}-cat`} label="Category">
          <OptionSelect
            id={`${id}-cat`}
            ariaLabel="Category"
            value={category}
            onValueChange={setCategory}
            options={DISCOVERY_CATEGORIES.map((c) => ({ value: c, label: c }))}
          />
        </FormField>
      </div>
      <div className="mt-auto flex flex-wrap items-center justify-between gap-3 pt-4">
        <AiSwitch id={`${id}-ai`} checked={assess} configured={aiConfigured} onChange={setAssess} />
        <Button
          disabled={!valid || busy || start.isPending}
          onClick={() => start.mutate({ keywords, days: Number(days), max_per_keyword: max, category, assess })}
        >
          {start.isPending ? <LoaderCircle className="animate-spin" aria-hidden /> : <Play aria-hidden />}
          {busy ? "crt.sh batch running" : "Start crt.sh batch"}
        </Button>
      </div>
      {start.isError && (
        <p role="alert" className="mt-2 text-sm text-destructive">
          {errorMessage(start.error)}
        </p>
      )}
    </section>
  );
}

function SnowballCard({ busy }: { busy: boolean }) {
  const id = useId();
  const { data: seeds = [], isLoading } = useAutoSeeds();
  const [excluded, setExcluded] = useState<Set<string>>(new Set());
  const [depth, setDepth] = useState("2");
  const [maxDomains, setMaxDomains] = useState("100");
  const [assess, setAssess, aiConfigured] = useAiToggle();
  const start = useStart<SnowballJobInput>(api.auto.startSnowball);
  const chosen = seeds.filter((s) => !excluded.has(s.id)).map((s) => s.id);
  const max = Number(maxDomains);
  const valid = chosen.length > 0 && max >= 1 && max <= 500;

  const toggle = (seedId: string, on: boolean) =>
    setExcluded((old) => {
      const next = new Set(old);
      if (on) next.delete(seedId);
      else next.add(seedId);
      return next;
    });

  return (
    <section aria-labelledby={`${id}-title`} className="flex flex-col rounded-xl border bg-card p-4 shadow-xs">
      <h2 id={`${id}-title`} className="flex items-center gap-2 font-medium">
        <Network className="size-4 text-primary" aria-hidden /> Snowball
      </h2>
      <p className="mb-3 text-sm text-muted-foreground">
        Starts from live sites that look illegal and follows where they redirect and the domains their front page links to, depth by
        depth.
      </p>
      <p id={`${id}-seeds`} className="mb-1 text-sm font-medium">
        Seeds ({chosen.length} of {seeds.length})
      </p>
      {isLoading ? (
        <p className="text-sm text-muted-foreground">Loading…</p>
      ) : seeds.length === 0 ? (
        <p className="rounded-md border border-dashed px-3 py-2 text-sm text-muted-foreground">
          No seeds yet. A seed is a live candidate the team marked Approved / Ready to Submit, one the organizers accepted, or one the AI
          rated likely illegal. Check some sites first.
        </p>
      ) : (
        <ul aria-labelledby={`${id}-seeds`} className="max-h-48 divide-y overflow-y-auto rounded-md border">
          {seeds.map((seed) => (
            <li key={seed.id} className="flex items-center gap-2 px-3 py-1.5 text-sm">
              <Checkbox
                id={`${id}-seed-${seed.id}`}
                checked={!excluded.has(seed.id)}
                onCheckedChange={(value) => toggle(seed.id, value === true)}
                aria-label={`Use ${seed.normalized_url} as a seed`}
              />
              <Link to={`/candidates/${seed.id}`} className="min-w-0 flex-1 truncate font-mono text-xs hover:underline">
                {seed.normalized_url}
              </Link>
              <span className="hidden text-xs text-muted-foreground sm:inline">{seed.reason}</span>
              <SiteStatusBadge status={seed.site_status} />
            </li>
          ))}
        </ul>
      )}
      <div className="mt-3 grid gap-3 sm:grid-cols-2">
        <FormField id={`${id}-depth`} label="Depth" hint="1 = only the seeds' links">
          <OptionSelect
            id={`${id}-depth`}
            ariaLabel="Depth"
            value={depth}
            onValueChange={setDepth}
            options={[
              { value: "1", label: "1" },
              { value: "2", label: "2" },
              { value: "3", label: "3" },
            ]}
          />
        </FormField>
        <FormField id={`${id}-max`} label="Max domains checked" hint="The run stops when reached">
          <Input id={`${id}-max`} type="number" min={1} max={500} value={maxDomains} onChange={(e) => setMaxDomains(e.target.value)} />
        </FormField>
      </div>
      <div className="mt-auto flex flex-wrap items-center justify-between gap-3 pt-4">
        <AiSwitch id={`${id}-ai`} checked={assess} configured={aiConfigured} onChange={setAssess} />
        <Button
          disabled={!valid || busy || start.isPending}
          onClick={() => start.mutate({ seed_ids: chosen, depth: Number(depth), max_domains: max, max_seeds: 100, assess })}
        >
          {start.isPending ? <LoaderCircle className="animate-spin" aria-hidden /> : <Play aria-hidden />}
          {busy ? "Snowball running" : "Start snowball"}
        </Button>
      </div>
      {start.isError && (
        <p role="alert" className="mt-2 text-sm text-destructive">
          {errorMessage(start.error)}
        </p>
      )}
    </section>
  );
}

const PROGRESS_LABELS: [keyof AutoJobProgress, string][] = [
  ["found", "found"],
  ["added", "new"],
  ["skipped", "skipped"],
  ["checked", "checked"],
  ["reachable", "reachable"],
  ["assessed", "AI-assessed"],
  ["likely_illegal", "likely illegal"],
  ["rejected", "rejected"],
  ["errors", "errors"],
];

const STATUS_STYLE: Record<AutoJob["status"], string> = {
  running: "bg-outcome-pending",
  stopping: "bg-[#f2a600]",
  done: "bg-outcome-valid",
  stopped: "bg-muted-foreground/50",
  failed: "bg-destructive",
};

function JobsPanel({ jobs }: { jobs: AutoJob[] }) {
  const timeZone = useDisplayTimeZone();
  const client = useQueryClient();
  const stop = useMutation<AutoJob, ApiError, string>({
    mutationFn: api.auto.stop,
    onSuccess: () => void client.invalidateQueries({ queryKey: queryKeys.autoJobs }),
  });

  return (
    <section aria-label="Auto-discovery runs" className="rounded-xl border bg-card shadow-xs">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b px-4 py-2.5">
        <h2 className="font-medium">Runs</h2>
        <Button asChild size="xs" variant="outline">
          <Link to={REVIEW_LINK}>Review reachable candidates, best AI score first</Link>
        </Button>
      </div>
      {jobs.length === 0 ? (
        <p className="px-4 py-6 text-center text-sm text-muted-foreground">No runs yet since the server started.</p>
      ) : (
        <ul className="divide-y">
          {jobs.map((job) => (
            <li key={job.id} className="space-y-2 px-4 py-3">
              <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
                <span className="font-medium">{KIND_LABEL[job.kind]}</span>
                <span className="inline-flex items-center gap-1.5 rounded-full border px-2 py-0.5 text-xs">
                  <span aria-hidden className={cn("size-1.5 rounded-full", STATUS_STYLE[job.status])} />
                  {job.status}
                </span>
                <span className="text-xs text-muted-foreground">
                  {formatTime(job.started_at, timeZone)}
                  {job.finished_at && ` – ${formatTime(job.finished_at, timeZone)}`}
                  {job.actor && ` · ${job.actor}`}
                </span>
                {isActive(job) && (
                  <Button
                    size="xs"
                    variant="outline"
                    className="ml-auto"
                    disabled={job.status === "stopping" || stop.isPending}
                    onClick={() => stop.mutate(job.id)}
                    aria-label={`Stop ${KIND_LABEL[job.kind]}`}
                  >
                    <Square aria-hidden /> {job.status === "stopping" ? "Stopping…" : "Stop"}
                  </Button>
                )}
              </div>
              <p className={cn("text-sm", job.status === "failed" ? "text-destructive" : "text-muted-foreground")} aria-live="polite">
                {isActive(job) && <LoaderCircle className="mr-1 inline size-3.5 animate-spin" aria-hidden />}
                {job.message}
              </p>
              <ul aria-label={`Progress of ${KIND_LABEL[job.kind]}`} className="flex flex-wrap gap-1.5">
                {PROGRESS_LABELS.map(([key, label]) => (
                  <li
                    key={key}
                    className={cn(
                      "rounded-md border px-2 py-0.5 text-xs",
                      key === "likely_illegal" && (job.progress[key] ?? 0) > 0 && "border-primary font-medium",
                      key === "errors" && (job.progress[key] ?? 0) > 0 && "border-destructive text-destructive",
                    )}
                  >
                    <span className="tabular">{job.progress[key] ?? 0}</span> {label}
                  </li>
                ))}
              </ul>
              {(job.warnings ?? []).map((warning) => (
                <p key={warning} className="text-xs text-[#9a6700] dark:text-[#f2a600]">
                  Warning: {warning}
                </p>
              ))}
              {(job.rejected ?? []).length > 0 && (
                <details className="text-xs">
                  <summary className="cursor-pointer text-muted-foreground">
                    Rejected by the quality gate ({job.rejected!.length}): not recorded
                  </summary>
                  <ul aria-label={`Rejected hosts of ${KIND_LABEL[job.kind]}`} className="mt-1 max-h-56 divide-y overflow-auto rounded-md border">
                    {job.rejected!.map((row) => (
                      <li key={`${row.host}-${row.source}`} className="flex flex-wrap gap-x-3 px-2 py-1">
                        <span className="font-mono">{row.host}</span>
                        <span className="text-muted-foreground">{row.reason}</span>
                      </li>
                    ))}
                  </ul>
                </details>
              )}
              {job.log.length > 0 && (
                <details className="text-xs">
                  <summary className="cursor-pointer text-muted-foreground">Log ({job.log.length} lines)</summary>
                  <pre className="mt-1 max-h-56 overflow-auto rounded-md bg-muted p-2 font-mono whitespace-pre-wrap">{job.log.join("\n")}</pre>
                </details>
              )}
            </li>
          ))}
        </ul>
      )}
      {stop.isError && (
        <p role="alert" className="px-4 pb-3 text-sm text-destructive">
          {errorMessage(stop.error)}
        </p>
      )}
    </section>
  );
}

function SourceTable() {
  const { data: rows = [] } = useSourceStats();
  return (
    <section aria-labelledby="source-perf-title" className="rounded-xl border bg-card shadow-xs">
      <div className="border-b px-4 py-2.5">
        <h2 id="source-perf-title" className="font-medium">
          Which sources pay off
        </h2>
        <p className="text-xs text-muted-foreground">All candidates, grouped by where they were found. Spend time on the sources with valid points.</p>
      </div>
      {rows.length === 0 ? (
        <p className="px-4 py-6 text-center text-sm text-muted-foreground">No candidates yet.</p>
      ) : (
        <div className="overflow-x-auto">
          <table aria-labelledby="source-perf-title" className="w-full text-sm">
            <thead className="text-left text-xs text-muted-foreground">
              <tr className="border-b">
                <th scope="col" className="px-4 py-2 font-medium">Source</th>
                <th scope="col" className="px-3 py-2 text-right font-medium">Candidates</th>
                <th scope="col" className="px-3 py-2 text-right font-medium">Reachable</th>
                <th scope="col" className="px-3 py-2 text-right font-medium">AI: likely illegal</th>
                <th scope="col" className="px-3 py-2 text-right font-medium">Submitted</th>
                <th scope="col" className="px-4 py-2 text-right font-medium">Valid</th>
              </tr>
            </thead>
            <tbody className="tabular">
              {rows.map((row) => (
                <tr key={row.source} className="border-b last:border-0">
                  <th scope="row" className="px-4 py-2 text-left font-normal">{row.source}</th>
                  <td className="px-3 py-2 text-right">{row.candidates}</td>
                  <td className="px-3 py-2 text-right">{row.reachable}</td>
                  <td className="px-3 py-2 text-right">{row.likely_illegal}</td>
                  <td className="px-3 py-2 text-right">{row.submitted}</td>
                  <td className="px-4 py-2 text-right font-medium">{row.valid}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

