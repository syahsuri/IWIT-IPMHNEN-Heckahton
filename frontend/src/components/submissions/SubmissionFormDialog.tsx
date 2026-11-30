import { useMutation } from "@tanstack/react-query";
import { CircleX, Link2, LoaderCircle, TriangleAlert } from "lucide-react";
import { useEffect, useId, useState, type FormEvent } from "react";

import { FormField, textareaClass } from "@/components/FormField";
import { OptionSelect } from "@/components/OptionSelect";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { useDisplayTimeZone, useInvalidateResearchData, useTeam, useUrlCheck } from "@/hooks/queries";
import { useActor } from "@/hooks/useActor";
import { fromLocalInput, nowLocalInput, sameInstant, toLocalInput } from "@/lib/datetime";
import { errorMessage, fieldErrors, isApiError } from "@/lib/errors";
import { formatDateTime } from "@/lib/format";
import { OFFICIAL_STATUS_OPTIONS } from "@/lib/submissions";
import { api, type ApiError } from "@/services/api";
import type { Candidate, OfficialStatus, Submission, SubmissionInput } from "@/types/api";

interface FormState {
  submitted_url: string;
  submitted_by: string;
  submitted_at: string;
  official_status: OfficialStatus;
  rejection_reason: string;
  official_notes: string;
}

function initial(submission: Submission | undefined, candidate: Candidate | undefined, actor: string): FormState {
  return {
    submitted_url: submission?.submitted_url ?? candidate?.normalized_url ?? "",
    submitted_by: submission?.submitted_by ?? actor,
    submitted_at: submission ? toLocalInput(submission.submitted_at) : nowLocalInput(),
    official_status: submission?.official_status ?? "Pending",
    rejection_reason: submission?.rejection_reason ?? "",
    official_notes: submission?.official_notes ?? "",
  };
}

/**
 * Record a submission that a team member has already made through the official
 * competition form (or edit one). IWIT never submits anything itself.
 */
export function SubmissionFormDialog({
  open,
  onOpenChange,
  candidate,
  submission,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  candidate?: Candidate;
  submission?: Submission;
}) {
  const id = useId();
  const [actor] = useActor();
  const timeZone = useDisplayTimeZone();
  const { data: team = [] } = useTeam();
  const [form, setForm] = useState<FormState>(() => initial(submission, candidate, actor));
  const [conflict, setConflict] = useState<Submission[] | null>(null);
  const invalidate = useInvalidateResearchData();
  const check = useUrlCheck(form.submitted_url);

  const save = useMutation<Submission, ApiError, { allowDuplicate: boolean }>({
    mutationFn: ({ allowDuplicate }) => {
      const input: SubmissionInput = {
        candidate_id: candidate?.id ?? "",
        submitted_url: form.submitted_url.trim(),
        submitted_by: form.submitted_by.trim(),
        submitted_at: fromLocalInput(form.submitted_at),
        official_status: form.official_status,
        rejection_reason: form.official_status === "Rejected" ? form.rejection_reason.trim() : "",
        official_notes: form.official_notes.trim(),
      };
      if (!submission) return api.submissions.create(input, allowDuplicate);
      const diff: Partial<SubmissionInput> = {};
      if (input.submitted_url !== submission.submitted_url) diff.submitted_url = input.submitted_url;
      if (input.submitted_by !== submission.submitted_by) diff.submitted_by = input.submitted_by;
      if (!sameInstant(input.submitted_at, submission.submitted_at)) diff.submitted_at = input.submitted_at;
      if (input.official_status !== submission.official_status) diff.official_status = input.official_status;
      if (input.rejection_reason !== submission.rejection_reason) diff.rejection_reason = input.rejection_reason;
      if (input.official_notes !== submission.official_notes) diff.official_notes = input.official_notes;
      return api.submissions.update(submission.id, diff, submission.updated_at);
    },
    onSuccess: () => {
      invalidate();
      onOpenChange(false);
    },
    onError: (error) => {
      if (isApiError(error, "already_submitted")) setConflict((error.body.matches as Submission[]) ?? []);
    },
  });

  useEffect(() => {
    if (open) {
      setForm(initial(submission, candidate, actor));
      setConflict(null);
      save.reset();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, submission?.id, candidate?.id]);

  const set = <K extends keyof FormState>(key: K, value: FormState[K]) => {
    setForm((f) => ({ ...f, [key]: value }));
    if (key === "submitted_url") setConflict(null);
  };
  const f = (name: string) => `${id}-${name}`;
  const errors = fieldErrors(save.error);
  const generalError =
    save.error && !isApiError(save.error, "already_submitted") && Object.keys(errors).length === 0 ? errorMessage(save.error) : null;

  const names = team.map((m) => m.name);
  if (form.submitted_by && !names.includes(form.submitted_by)) names.push(form.submitted_by);
  const priorSubmissions = (check.data?.submission_matches ?? []).filter((s) => s.id !== submission?.id);
  const autoLink = check.data?.candidate_matches[0];
  const canSave = form.submitted_url.trim() && form.submitted_by.trim() && form.submitted_at && !save.isPending;

  function submit(event: FormEvent) {
    event.preventDefault();
    save.mutate({ allowDuplicate: false });
  }

  return (
    <Dialog open={open} onOpenChange={(next) => !save.isPending && onOpenChange(next)}>
      <DialogContent className="max-h-[90vh] overflow-y-auto bg-card sm:max-w-xl">
        <DialogHeader>
          <DialogTitle>{submission ? "Edit submission" : "Record submission"}</DialogTitle>
          <DialogDescription>
            {submission
              ? `${submission.id} · changing the URL or time affects scoring and tie-breaks.`
              : "Record a submission already made through the official competition form."}
          </DialogDescription>
        </DialogHeader>

        <form id={f("form")} onSubmit={submit} className="grid gap-4" noValidate>
          <FormField id={f("url")} label="Submitted URL" required error={errors.submitted_url}>
            <Input
              id={f("url")}
              value={form.submitted_url}
              onChange={(e) => set("submitted_url", e.target.value)}
              placeholder="Exactly as entered in the official form"
              className="bg-card font-mono text-[13px]"
              autoComplete="off"
              spellCheck={false}
              autoFocus={!candidate && !submission}
            />
          </FormField>

          <div role="status" aria-live="polite" className="space-y-1.5 rounded-md border bg-muted/40 px-3 py-2 text-xs empty:hidden">
            {check.data && !check.data.valid && (
              <p className="flex items-start gap-1.5 text-destructive">
                <CircleX className="mt-px size-3.5 shrink-0" aria-hidden /> {check.data.error_message}
              </p>
            )}
            {check.data?.valid && (
              <p>
                <span className="text-muted-foreground">Normalized </span>
                <span className="font-mono text-[13px]">{check.data.normalized}</span>
              </p>
            )}
            {candidate ? (
              <p className="flex items-center gap-1.5">
                <Link2 className="size-3.5 text-muted-foreground" aria-hidden />
                <span>
                  Linked to <span className="font-mono font-medium">{candidate.id}</span>
                </span>
              </p>
            ) : (
              check.data?.valid &&
              !submission && (
                <p className="flex items-center gap-1.5">
                  <Link2 className="size-3.5 text-muted-foreground" aria-hidden />
                  {autoLink ? (
                    <span>
                      Will link to <span className="font-mono font-medium">{autoLink.id}</span>
                      {autoLink.researcher && ` (${autoLink.researcher})`}
                    </span>
                  ) : (
                    <span className="text-muted-foreground">No matching candidate — recorded without a link</span>
                  )}
                </p>
              )
            )}
            {priorSubmissions.length > 0 && (
              <p className="flex items-start gap-1.5 text-warning-text">
                <TriangleAlert className="mt-px size-3.5 shrink-0" aria-hidden />
                Already submitted {priorSubmissions.length}×:{" "}
                {priorSubmissions.map((s) => `${s.id} (${s.official_status})`).join(", ")}
              </p>
            )}
          </div>

          {conflict && (
            <div className="rounded-md border border-warning-border bg-warning-bg p-3 text-sm text-warning-text">
              <p className="flex items-center gap-2 font-medium">
                <TriangleAlert className="size-4" aria-hidden /> This URL was already submitted by the team
              </p>
              <ul className="mt-2 space-y-1 text-xs">
                {conflict.map((s) => (
                  <li key={s.id} className="flex flex-wrap gap-x-3">
                    <span className="font-mono font-medium">{s.id}</span>
                    <span>{formatDateTime(s.submitted_at, timeZone)}</span>
                    <span>{s.submitted_by}</span>
                    <span>{s.official_status}</span>
                  </li>
                ))}
              </ul>
              <div className="mt-3 flex flex-wrap items-center gap-3">
                <Button type="button" size="sm" variant="outline" onClick={() => save.mutate({ allowDuplicate: true })} disabled={save.isPending}>
                  Record anyway
                </Button>
                <span className="text-xs">Only if it really was submitted again on the official form.</span>
              </div>
            </div>
          )}

          <div className="grid gap-4 sm:grid-cols-2">
            <FormField id={f("by")} label="Submitted by" required error={errors.submitted_by}>
              {names.length > 0 ? (
                <OptionSelect
                  id={f("by")}
                  value={form.submitted_by || undefined}
                  placeholder="Choose member"
                  onValueChange={(v) => set("submitted_by", v)}
                  options={names.map((n) => ({ value: n, label: n }))}
                />
              ) : (
                <Input id={f("by")} value={form.submitted_by} onChange={(e) => set("submitted_by", e.target.value)} className="bg-card" />
              )}
            </FormField>
            <FormField
              id={f("at")}
              label="Submitted at"
              required
              error={errors.submitted_at}
              hint="Exact time of the official submission — used for tie-breaks"
            >
              <Input
                id={f("at")}
                type="datetime-local"
                step={1}
                value={form.submitted_at}
                onChange={(e) => set("submitted_at", e.target.value)}
                className="bg-card"
              />
            </FormField>
            <FormField id={f("status")} label="Official status" hint="Usually Pending until organizers decide">
              <OptionSelect
                id={f("status")}
                value={form.official_status}
                onValueChange={(v) => set("official_status", v as OfficialStatus)}
                options={OFFICIAL_STATUS_OPTIONS}
              />
            </FormField>
            {form.official_status === "Rejected" && (
              <FormField id={f("reason")} label="Rejection reason" error={errors.rejection_reason}>
                <Input id={f("reason")} value={form.rejection_reason} onChange={(e) => set("rejection_reason", e.target.value)} className="bg-card" />
              </FormField>
            )}
          </div>

          <FormField id={f("notes")} label="Official notes" error={errors.official_notes}>
            <Textarea
              id={f("notes")}
              value={form.official_notes}
              onChange={(e) => set("official_notes", e.target.value)}
              placeholder="Confirmation number, organizer message…"
              className={textareaClass}
            />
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
          <Button type="submit" form={f("form")} disabled={!canSave}>
            {save.isPending && <LoaderCircle className="animate-spin" aria-hidden />}
            Save submission
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
