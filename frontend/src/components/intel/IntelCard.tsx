import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Bot, LoaderCircle, Plus, Radar, Wand2 } from "lucide-react";
import { useId, useState, type ReactNode } from "react";

import { AIVerdictBadge, SiteStatusBadge } from "@/components/intel/IntelBadges";
import { Button } from "@/components/ui/button";
import { queryKeys, useAIStatus, useIntel, useInvalidateResearchData } from "@/hooks/queries";
import { errorMessage } from "@/lib/errors";
import { formatDateTime } from "@/lib/format";
import { api, type ApiError } from "@/services/api";
import type { AddCandidatesResult, AssessResult, Candidate, SiteCheckResult } from "@/types/api";

/** Hosts worth recording as new candidates: the redirect target and domains the page links to. */
function linkedHosts(finalUrl: string, redirected: boolean, outbound: string[]): string[] {
  const hosts: string[] = [];
  if (redirected && finalUrl) {
    try {
      hosts.push(new URL(finalUrl).hostname.replace(/^www\./, ""));
    } catch {
      /* not a URL */
    }
  }
  return [...new Set([...hosts, ...outbound])];
}

/**
 * Passive site check and AI assessment of one candidate. Both are advisory:
 * nothing here changes the review status; "Use AI suggestion" only fills the
 * category and evidence notes, which a person can still edit.
 */
export function IntelCard({ candidate, timeZone }: { candidate: Candidate; timeZone?: string }) {
  const headingId = useId();
  const client = useQueryClient();
  const invalidate = useInvalidateResearchData();
  const { data: intel } = useIntel(candidate.id);
  const { data: aiStatus } = useAIStatus();
  const [addResult, setAddResult] = useState<string | null>(null);

  const refresh = () => {
    invalidate();
    void client.invalidateQueries({ queryKey: queryKeys.intel(candidate.id) });
  };
  const check = useMutation<SiteCheckResult, ApiError, void>({ mutationFn: () => api.intel.siteCheck(candidate.id), onSuccess: refresh });
  const assess = useMutation<AssessResult, ApiError, void>({ mutationFn: () => api.intel.assess(candidate.id), onSuccess: refresh });
  const apply = useMutation<Candidate, ApiError, void>({
    mutationFn: () => {
      const ai = intel?.ai;
      if (!ai) throw new Error("No AI assessment");
      const notes = ai.evidence_notes.trim();
      const evidence_notes = notes
        ? candidate.evidence_notes.includes(notes)
          ? candidate.evidence_notes
          : [candidate.evidence_notes.trim(), `[AI ${ai.model}] ${notes}`].filter(Boolean).join("\n\n")
        : candidate.evidence_notes;
      return api.candidates.update(candidate.id, { category: ai.category, evidence_notes }, false, candidate.updated_at);
    },
    onSuccess: refresh,
  });
  const site = intel?.site ?? null;
  const ai = intel?.ai ?? null;
  const hosts = site ? linkedHosts(site.final_url, site.status === "Redirected", site.outbound_domains) : [];
  const addLinked = useMutation<AddCandidatesResult | null, ApiError, void>({
    mutationFn: async () => {
      const classified = await api.discovery.classify(hosts);
      const fresh = classified.rows.filter((r) => r.status === "new" && r.normalized).map((r) => r.normalized as string);
      if (fresh.length === 0) return null;
      return api.discovery.addCandidates({
        urls: fresh,
        category: candidate.category,
        discovery_source: `Linked from ${candidate.normalized_url}`,
        researcher: candidate.researcher,
        priority: candidate.priority,
      });
    },
    onSuccess: (result) => {
      setAddResult(result ? `Added ${result.created.length} new candidate(s).` : "All linked domains are already recorded or are common platforms.");
      invalidate();
    },
  });

  const aiReady = aiStatus?.configured === true;
  const busy = check.isPending || assess.isPending;
  const error = check.error ?? assess.error ?? apply.error ?? addLinked.error;

  return (
    <section aria-labelledby={headingId} className="min-w-0 rounded-xl border bg-card p-5 shadow-xs">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 id={headingId} className="text-sm font-semibold">
            Site check &amp; AI
          </h2>
          <p className="mt-0.5 text-xs text-muted-foreground">
            One passive request to the front page (no crawling, nothing submitted). The AI only suggests; the team decides.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button size="sm" variant="outline" disabled={busy} onClick={() => check.mutate()}>
            {check.isPending ? <LoaderCircle className="animate-spin" aria-hidden /> : <Radar aria-hidden />}
            {site ? "Re-check site" : "Check site"}
          </Button>
          <Button
            size="sm"
            variant="outline"
            disabled={busy || !aiReady}
            title={aiReady ? undefined : "Set IWIT_AI_API_KEY in backend/.env to enable the AI assistant"}
            onClick={() => assess.mutate()}
          >
            {assess.isPending ? <LoaderCircle className="animate-spin" aria-hidden /> : <Bot aria-hidden />}
            AI assess
          </Button>
        </div>
      </div>

      {error && (
        <p role="alert" className="mt-3 text-xs text-destructive">
          {errorMessage(error)}
        </p>
      )}
      {!aiReady && aiStatus && (
        <p className="mt-3 text-xs text-muted-foreground">AI assistant not configured: set IWIT_AI_API_KEY in backend/.env and restart the API.</p>
      )}

      <div className="mt-4 grid gap-5 md:grid-cols-2">
        <div className="min-w-0 space-y-2 text-sm">
          <h3 className="text-xs font-medium text-muted-foreground">Site</h3>
          {!site ? (
            <p className="text-xs text-muted-foreground">Not checked yet.</p>
          ) : (
            <>
              <div className="flex flex-wrap items-center gap-2">
                <SiteStatusBadge status={site.status} />
                {site.http_status != null && <span className="tabular text-xs text-muted-foreground">HTTP {site.http_status}</span>}
                <span className="tabular text-xs text-muted-foreground">{formatDateTime(site.checked_at, timeZone)}</span>
              </div>
              {site.note && <p className="text-xs text-muted-foreground">{site.note}</p>}
              <Fact label="Title">{site.title}</Fact>
              <Fact label="Final URL">{site.final_url && <code className="font-mono text-xs break-all">{site.final_url}</code>}</Fact>
              {site.redirect_chain.length > 1 && (
                <Fact label="Redirects">
                  <span className="font-mono text-xs break-all">{site.redirect_chain.join(" → ")}</span>
                </Fact>
              )}
              {site.js_redirect && (
                <Fact label="Script redirect (not followed)">
                  <code className="font-mono text-xs break-all">{site.js_redirect}</code>
                </Fact>
              )}
              {Object.keys(site.keyword_hits).length > 0 && (
                <Fact label="Keyword hits">
                  <ul className="space-y-0.5 text-xs">
                    {Object.entries(site.keyword_hits).map(([category, words]) => (
                      <li key={category}>
                        <span className="font-medium">{category}:</span> {words.join(", ")}
                      </li>
                    ))}
                  </ul>
                </Fact>
              )}
              {site.error && <Fact label="Error">{site.error}</Fact>}
              {site.text_excerpt && (
                <details className="text-xs">
                  <summary className="cursor-pointer text-muted-foreground hover:text-foreground">Visible text excerpt</summary>
                  <p className="mt-1 max-h-48 overflow-y-auto rounded-md bg-muted px-2.5 py-2 whitespace-pre-line">{site.text_excerpt}</p>
                </details>
              )}
              {hosts.length > 0 && (
                <div className="rounded-md border px-3 py-2 text-xs">
                  <p className="text-muted-foreground">
                    {site.status === "Redirected" ? "Redirect target and linked domains" : "Linked domains"}:{" "}
                    <span className="font-mono text-foreground">{hosts.slice(0, 8).join(", ")}</span>
                    {hosts.length > 8 && ` +${hosts.length - 8} more`}
                  </p>
                  <Button size="xs" variant="outline" className="mt-2" disabled={addLinked.isPending} onClick={() => addLinked.mutate()}>
                    <Plus aria-hidden /> Add new ones as candidates
                  </Button>
                  {addResult && (
                    <p role="status" className="mt-1 text-success-text">
                      {addResult}
                    </p>
                  )}
                </div>
              )}
            </>
          )}
        </div>

        <div className="min-w-0 space-y-2 text-sm">
          <h3 className="text-xs font-medium text-muted-foreground">AI suggestion</h3>
          {!ai ? (
            <p className="text-xs text-muted-foreground">
              Not assessed yet.{site ? "" : " Check the site first so the AI can read the page, not just the domain name."}
            </p>
          ) : (
            <>
              <div className="flex flex-wrap items-center gap-2">
                <AIVerdictBadge verdict={ai.verdict} confidence={ai.confidence} />
                <span className="text-xs font-medium">{ai.category}</span>
              </div>
              <p className="tabular text-xs text-muted-foreground">
                {ai.model} · {formatDateTime(ai.assessed_at, timeZone)}
                {!ai.used_site_snapshot && " · domain name only"}
              </p>
              {ai.summary && <p className="text-sm">{ai.summary}</p>}
              {ai.indicators.length > 0 && (
                <ul className="list-disc space-y-0.5 pl-4 text-xs">
                  {ai.indicators.map((indicator) => (
                    <li key={indicator}>{indicator}</li>
                  ))}
                </ul>
              )}
              {ai.evidence_notes && (
                <Fact label="Draft evidence notes">
                  <span className="text-xs whitespace-pre-line">{ai.evidence_notes}</span>
                </Fact>
              )}
              <Button size="xs" variant="outline" disabled={apply.isPending} onClick={() => apply.mutate()}>
                <Wand2 aria-hidden /> Use AI suggestion (category + notes)
              </Button>
              {apply.isSuccess && (
                <p role="status" className="text-xs text-success-text">
                  Category and evidence notes updated.
                </p>
              )}
            </>
          )}
        </div>
      </div>
    </section>
  );
}

function Fact({ label, children }: { label: string; children: ReactNode }) {
  if (!children) return null;
  return (
    <div className="min-w-0">
      <p className="text-xs text-muted-foreground">{label}</p>
      <div className="mt-0.5 break-words">{children}</div>
    </div>
  );
}
