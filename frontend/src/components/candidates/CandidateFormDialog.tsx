import { useMutation } from "@tanstack/react-query";
import { LoaderCircle, TriangleAlert } from "lucide-react";
import { useEffect, useId, useMemo, useState, type FormEvent } from "react";

import { FormField, textareaClass } from "@/components/FormField";
import { OptionSelect } from "@/components/OptionSelect";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { useFacets, useInvalidateResearchData, useTeam } from "@/hooks/queries";
import { useActor } from "@/hooks/useActor";
import { EVIDENCE_GATED, INTERNAL_STATUSES, PRIORITIES, QUALITIES } from "@/lib/candidates";
import { errorMessage, fieldErrors, isApiError } from "@/lib/errors";
import { api, type ApiError } from "@/services/api";
import type { Candidate, CandidateInput, CandidateSummary, EvidenceQuality, InternalStatus, Priority } from "@/types/api";

import { UrlCheckPreview } from "./UrlCheckPreview";

interface FormState {
  original_url: string;
  category: string;
  discovery_source: string;
  discovery_date: string;
  researcher: string;
  evidence_url: string;
  evidence_notes: string;
  evidence_quality: string;
  internal_status: InternalStatus;
  priority: Priority;
  reviewer_notes: string;
}

function initialState(candidate: Candidate | undefined, actor: string): FormState {
  return {
    original_url: candidate?.original_url ?? "",
    category: candidate?.category ?? "",
    discovery_source: candidate?.discovery_source ?? "",
    discovery_date: candidate?.discovery_date ?? "",
    researcher: candidate?.researcher ?? actor,
    evidence_url: candidate?.evidence_url ?? "",
    evidence_notes: candidate?.evidence_notes ?? "",
    evidence_quality: candidate?.evidence_quality ?? "",
    internal_status: candidate?.internal_status ?? "New",
    priority: candidate?.priority ?? "Medium",
    reviewer_notes: candidate?.reviewer_notes ?? "",
  };
}

function toInput(form: FormState): CandidateInput {
  return {
    original_url: form.original_url.trim(),
    category: form.category.trim() || "Uncategorized",
    discovery_source: form.discovery_source.trim(),
    discovery_date: form.discovery_date || null,
    researcher: form.researcher.trim(),
    evidence_url: form.evidence_url.trim(),
    evidence_notes: form.evidence_notes.trim(),
    evidence_quality: (form.evidence_quality || null) as EvidenceQuality | null,
    internal_status: form.internal_status,
    priority: form.priority,
    reviewer_notes: form.reviewer_notes.trim(),
  };
}

/** Only fields that differ from the saved record (PATCH semantics). */
function changedFields(next: CandidateInput, saved: CandidateInput): Partial<CandidateInput> {
  const diff: Partial<CandidateInput> = {};
  for (const key of Object.keys(next) as (keyof CandidateInput)[]) {
    if (next[key] !== saved[key]) (diff as Record<string, unknown>)[key] = next[key];
  }
  return diff;
}

export function CandidateFormDialog({
  open,
  onOpenChange,
  candidate,
  hasEvidenceRecords = false,
  onSaved,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  candidate?: Candidate;
  hasEvidenceRecords?: boolean;
  onSaved?: (candidate: Candidate) => void;
}) {
  const id = useId();
  const [actor] = useActor();
  const editing = Boolean(candidate);
  const [form, setForm] = useState<FormState>(() => initialState(candidate, actor));
  const [conflict, setConflict] = useState<CandidateSummary[] | null>(null);
  const { data: facets } = useFacets();
  const { data: team = [] } = useTeam();
  const invalidate = useInvalidateResearchData();

  useEffect(() => {
    if (open) {
      setForm(initialState(candidate, actor));
      setConflict(null);
      save.reset();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, candidate?.id]);

  const save = useMutation<Candidate, ApiError, { allowDuplicate: boolean }>({
    mutationFn: ({ allowDuplicate }) => {
      const input = toInput(form);
      if (!candidate) return api.candidates.create(input, allowDuplicate);
      return api.candidates.update(
        candidate.id,
        changedFields(input, toInput(initialState(candidate, actor))),
        allowDuplicate,
        candidate.updated_at,
      );
    },
    onSuccess: (saved) => {
      invalidate();
      onSaved?.(saved);
      onOpenChange(false);
    },
    onError: (error) => {
      if (isApiError(error, "internal_duplicate")) setConflict((error.body.matches as CandidateSummary[]) ?? []);
    },
  });

  const errors = fieldErrors(save.error);
  const generalError =
    save.error && !isApiError(save.error, "internal_duplicate") && Object.keys(errors).length === 0 ? errorMessage(save.error) : null;

  const set = <K extends keyof FormState>(key: K, value: FormState[K]) => {
    setForm((f) => ({ ...f, [key]: value }));
    if (key === "original_url") setConflict(null);
  };

  const researcherOptions = useMemo(() => {
    const names = team.map((m) => m.name);
    if (form.researcher && !names.includes(form.researcher)) names.push(form.researcher);
    return [{ value: "", label: "Unassigned" }, ...names.map((n) => ({ value: n, label: n }))];
  }, [team, form.researcher]);

  const gated = EVIDENCE_GATED.includes(form.internal_status);
  const hasEvidence = Boolean(form.evidence_url.trim() || form.evidence_notes.trim() || hasEvidenceRecords);

  function submit(event: FormEvent) {
    event.preventDefault();
    save.mutate({ allowDuplicate: false });
  }

  const f = (name: string) => `${id}-${name}`;

  return (
    <Dialog open={open} onOpenChange={(next) => !save.isPending && onOpenChange(next)}>
      <DialogContent className="max-h-[90vh] overflow-y-auto bg-card sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle>{editing ? "Edit candidate" : "Add candidate"}</DialogTitle>
          <DialogDescription>
            Record what was found and why. Approval requires documented evidence; the official verdict is recorded separately.
          </DialogDescription>
        </DialogHeader>

        <form id={f("form")} onSubmit={submit} className="grid gap-4" noValidate>
          <FormField id={f("url")} label="Website URL" required error={errors.original_url}>
            <Input
              id={f("url")}
              value={form.original_url}
              onChange={(e) => set("original_url", e.target.value)}
              placeholder="https://example.id/path"
              autoComplete="off"
              spellCheck={false}
              aria-invalid={Boolean(errors.original_url)}
              className="bg-card font-mono text-[13px]"
              autoFocus={!editing}
            />
          </FormField>
          <UrlCheckPreview url={form.original_url} excludeId={candidate?.id} />

          {conflict && (
            <div className="rounded-md border border-warning-border bg-warning-bg p-3 text-sm text-warning-text">
              <p className="flex items-center gap-2 font-medium">
                <TriangleAlert className="size-4" aria-hidden /> This URL is already recorded internally
              </p>
              <ul className="mt-2 space-y-1 text-xs">
                {conflict.map((m) => (
                  <li key={m.id} className="flex flex-wrap gap-x-3">
                    <span className="font-mono font-medium">{m.id}</span>
                    <span className="break-all">{m.original_url}</span>
                    <span>{m.researcher || "Unassigned"}</span>
                  </li>
                ))}
              </ul>
              <div className="mt-3 flex flex-wrap items-center gap-3">
                <Button type="button" size="sm" variant="outline" onClick={() => save.mutate({ allowDuplicate: true })} disabled={save.isPending}>
                  Save anyway
                </Button>
                <span className="text-xs">It will be flagged as an internal duplicate.</span>
              </div>
            </div>
          )}

          <div className="grid gap-4 sm:grid-cols-2">
            <FormField id={f("category")} label="Category" error={errors.category}>
              <Input id={f("category")} list={f("categories")} value={form.category} onChange={(e) => set("category", e.target.value)} placeholder="e.g. Gambling" className="bg-card" />
              <datalist id={f("categories")}>
                {facets?.categories.map((c) => <option key={c} value={c} />)}
              </datalist>
            </FormField>
            <FormField id={f("researcher")} label="Researcher">
              <OptionSelect id={f("researcher")} value={form.researcher} onValueChange={(v) => set("researcher", v)} options={researcherOptions} />
            </FormField>
            <FormField id={f("source")} label="Discovery source" hint="Where it was found (search engine, advisory, news…)">
              <Input id={f("source")} list={f("sources")} value={form.discovery_source} onChange={(e) => set("discovery_source", e.target.value)} className="bg-card" />
              <datalist id={f("sources")}>
                {facets?.discovery_sources.map((s) => <option key={s} value={s} />)}
              </datalist>
            </FormField>
            <FormField id={f("date")} label="Discovery date" error={errors.discovery_date}>
              <Input id={f("date")} type="date" value={form.discovery_date} onChange={(e) => set("discovery_date", e.target.value)} className="bg-card" />
            </FormField>
            <FormField id={f("priority")} label="Priority">
              <OptionSelect id={f("priority")} value={form.priority} onValueChange={(v) => set("priority", v as Priority)} options={PRIORITIES.map((p) => ({ value: p, label: p }))} />
            </FormField>
            <FormField
              id={f("status")}
              label="Review status"
              hint={gated && !hasEvidence ? "Requires documented evidence: an evidence URL, notes, or an evidence record." : "The team's internal assessment"}
            >
              <OptionSelect
                id={f("status")}
                value={form.internal_status}
                onValueChange={(v) => set("internal_status", v as InternalStatus)}
                options={INTERNAL_STATUSES.map((s) => ({ value: s, label: s }))}
              />
            </FormField>
          </div>

          <fieldset className="grid gap-4 rounded-md border p-3 sm:grid-cols-2">
            <legend className="px-1 text-xs font-medium text-muted-foreground">Evidence summary</legend>
            <FormField id={f("evidence-url")} label="Evidence URL" error={errors.evidence_url} hint="A public source page (news, advisory…)">
              <Input id={f("evidence-url")} type="url" value={form.evidence_url} onChange={(e) => set("evidence_url", e.target.value)} placeholder="https://" className="bg-card" />
            </FormField>
            <FormField id={f("quality")} label="Evidence quality">
              <OptionSelect
                id={f("quality")}
                value={form.evidence_quality}
                onValueChange={(v) => set("evidence_quality", v)}
                options={[{ value: "", label: "Not rated" }, ...QUALITIES.map((q) => ({ value: q, label: q }))]}
              />
            </FormField>
            <FormField id={f("evidence-notes")} label="Evidence notes" className="sm:col-span-2" error={errors.evidence_notes}>
              <Textarea id={f("evidence-notes")} value={form.evidence_notes} onChange={(e) => set("evidence_notes", e.target.value)} className={textareaClass} />
            </FormField>
          </fieldset>

          <FormField id={f("reviewer-notes")} label="Reviewer notes" error={errors.reviewer_notes}>
            <Textarea id={f("reviewer-notes")} value={form.reviewer_notes} onChange={(e) => set("reviewer_notes", e.target.value)} className={textareaClass} />
          </FormField>

          {generalError && (
            <div role="alert" className="rounded-md border border-destructive/30 bg-destructive/5 px-3 py-2 text-sm text-destructive">
              <p>{generalError}</p>
              {isApiError(save.error, "edit_conflict") && (
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  className="mt-2"
                  onClick={() => {
                    invalidate();
                    onOpenChange(false);
                  }}
                >
                  Load latest and close
                </Button>
              )}
            </div>
          )}
        </form>

        <DialogFooter>
          <Button type="button" variant="outline" onClick={() => onOpenChange(false)} disabled={save.isPending}>
            Cancel
          </Button>
          <Button type="submit" form={f("form")} disabled={save.isPending || !form.original_url.trim()}>
            {save.isPending && <LoaderCircle className="animate-spin" aria-hidden />}
            Save candidate
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
