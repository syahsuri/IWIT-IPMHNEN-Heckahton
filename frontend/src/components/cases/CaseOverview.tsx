import { useState } from "react";

import { conflictHint, MessageList, Section, useCaseUpdate } from "@/components/cases/shared";
import { FormField, textareaClass } from "@/components/FormField";
import { OptionSelect } from "@/components/OptionSelect";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { useCaseHistory, useDisplayTimeZone } from "@/hooks/queries";
import { CASE_STATUS_LABEL, CATEGORY_CLAIMS } from "@/lib/cases";
import { fromLocalInput, toLocalInput } from "@/lib/datetime";
import { formatDateTime } from "@/lib/format";
import type { Case, CategoryClaim } from "@/types/api";

interface Draft {
  category_claim: CategoryClaim;
  found_at: string;
  summary: string;
  notes: string;
}

function draftOf(c: Case): Draft {
  return { category_claim: c.category_claim, found_at: toLocalInput(c.found_at), summary: c.summary, notes: c.notes };
}

export function CaseOverview({ caseData }: { caseData: Case }) {
  const update = useCaseUpdate(caseData);
  const [draft, setDraft] = useState<Draft | null>(null);
  const current = draft ?? draftOf(caseData);
  const locked = caseData.status === "submitted" || caseData.status === "updated";
  const set = (patch: Partial<Draft>) => setDraft({ ...current, ...patch });

  return (
    <div className="grid gap-4 lg:grid-cols-3">
      <Section title="Case details" className="lg:col-span-2" description="found_at is the time the team first found the seed; it must be before the submit time.">
        <form
          className="grid gap-3 sm:grid-cols-2"
          onSubmit={(e) => {
            e.preventDefault();
            update.mutate(
              {
                category_claim: current.category_claim,
                found_at: fromLocalInput(current.found_at),
                summary: current.summary,
                notes: current.notes,
              },
              { onSuccess: () => setDraft(null) },
            );
          }}
        >
          <FormField id="case-category" label="Category claim">
            <OptionSelect
              id="case-category"
              value={current.category_claim}
              onValueChange={(v) => set({ category_claim: v as CategoryClaim })}
              options={CATEGORY_CLAIMS}
            />
          </FormField>
          <FormField id="case-found" label="Found at (your local time)">
            <Input id="case-found" type="datetime-local" step="1" value={current.found_at} onChange={(e) => set({ found_at: e.target.value })} />
          </FormField>
          <FormField id="case-summary" label="Summary" className="sm:col-span-2" hint="2-4 sentences: what the site is and why it is illegal.">
            <Textarea id="case-summary" className={textareaClass} value={current.summary} onChange={(e) => set({ summary: e.target.value })} />
          </FormField>
          <FormField id="case-notes" label="Internal notes" className="sm:col-span-2" hint="Not printed in the dossier; still scanned for personal data before submit.">
            <Textarea id="case-notes" className={textareaClass} value={current.notes} onChange={(e) => set({ notes: e.target.value })} />
          </FormField>
          {update.error && <p className="text-xs text-destructive sm:col-span-2">{conflictHint(update.error)}</p>}
          <div className="flex gap-2 sm:col-span-2">
            <Button type="submit" size="sm" disabled={update.isPending || draft === null}>
              Save details
            </Button>
            {draft && (
              <Button type="button" size="sm" variant="ghost" onClick={() => setDraft(null)}>
                Discard changes
              </Button>
            )}
          </div>
        </form>
      </Section>

      <div className="space-y-4">
        <Section title="Readiness" description="Basic completeness. The full Lampiran C checklist is on the Dossier tab.">
          <div className="space-y-3">
            {caseData.readiness.ready ? (
              <p className="text-sm text-success-text">Complete enough to mark ready.</p>
            ) : (
              <MessageList items={caseData.readiness.missing} tone="error" />
            )}
            <MessageList items={caseData.readiness.warnings} tone="warning" />
            {!locked && (
              <div className="flex flex-wrap gap-2">
                {caseData.status === "draft" ? (
                  <Button size="sm" variant="outline" disabled={!caseData.readiness.ready || update.isPending} onClick={() => update.mutate({ status: "ready" })}>
                    Mark ready
                  </Button>
                ) : (
                  <Button size="sm" variant="outline" disabled={update.isPending} onClick={() => update.mutate({ status: "draft" })}>
                    Back to draft
                  </Button>
                )}
              </div>
            )}
            {locked && (
              <p className="text-xs text-muted-foreground">
                Status {CASE_STATUS_LABEL[caseData.status]} is set by the submission log. Evidence updates are recorded there.
              </p>
            )}
          </div>
        </Section>
        <HistoryCard caseId={caseData.id} />
      </div>
    </div>
  );
}

function HistoryCard({ caseId }: { caseId: string }) {
  const { data } = useCaseHistory(caseId);
  const timeZone = useDisplayTimeZone();
  return (
    <Section title="Versions">
      {!data || data.length === 0 ? (
        <p className="text-xs text-muted-foreground">No earlier versions.</p>
      ) : (
        <ol className="space-y-1.5 text-xs">
          {data.slice(0, 15).map((v, index) => (
            <li key={`${v.version}-${index}`} className="flex flex-wrap justify-between gap-2">
              <span>
                v{v.version ?? "?"} · {v.status ?? "?"} · {v.claims} claim(s)
              </span>
              <span className="tabular text-muted-foreground">
                {v.updated_at ? formatDateTime(String(v.updated_at), timeZone) : ""} {v.updated_by ?? ""}
              </span>
            </li>
          ))}
        </ol>
      )}
    </Section>
  );
}
