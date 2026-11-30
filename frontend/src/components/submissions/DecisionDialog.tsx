import { useMutation } from "@tanstack/react-query";
import { LoaderCircle } from "lucide-react";
import { useEffect, useId, useState, type FormEvent } from "react";

import { FormField, textareaClass } from "@/components/FormField";
import { OptionSelect } from "@/components/OptionSelect";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { useInvalidateResearchData } from "@/hooks/queries";
import { fromLocalInput, nowLocalInput } from "@/lib/datetime";
import { errorMessage } from "@/lib/errors";
import { OFFICIAL_STATUS_OPTIONS } from "@/lib/submissions";
import { api, type ApiError } from "@/services/api";
import type { OfficialStatus, StatusDecision, Submission } from "@/types/api";

/** Record the organizers' decision for one submission, with reason and time received. */
export function DecisionDialog({
  submission,
  initialStatus,
  onClose,
}: {
  submission: Submission | null;
  initialStatus?: OfficialStatus;
  onClose: () => void;
}) {
  const id = useId();
  const invalidate = useInvalidateResearchData();
  const [status, setStatus] = useState<OfficialStatus>("Pending");
  const [reason, setReason] = useState("");
  const [notes, setNotes] = useState("");
  const [receivedAt, setReceivedAt] = useState("");

  useEffect(() => {
    if (submission) {
      setStatus(initialStatus ?? submission.official_status);
      setReason(submission.rejection_reason);
      setNotes(submission.official_notes);
      setReceivedAt(nowLocalInput());
      save.reset();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [submission?.id, initialStatus]);

  const save = useMutation<Submission, ApiError, StatusDecision>({
    mutationFn: (decision) => api.submissions.setStatus(submission!.id, decision),
    onSuccess: () => {
      invalidate();
      onClose();
    },
  });

  function submit(event: FormEvent) {
    event.preventDefault();
    if (!submission) return;
    const decision: StatusDecision = { official_status: status, status_updated_at: fromLocalInput(receivedAt) };
    if (status === "Rejected" || reason !== submission.rejection_reason) decision.rejection_reason = status === "Rejected" ? reason.trim() : "";
    if (notes.trim() !== submission.official_notes) decision.official_notes = notes.trim();
    save.mutate(decision);
  }

  const f = (name: string) => `${id}-${name}`;
  return (
    <Dialog open={submission !== null} onOpenChange={(open) => !open && !save.isPending && onClose()}>
      <DialogContent className="bg-card sm:max-w-lg">
        <DialogHeader>
          <DialogTitle>Record official decision</DialogTitle>
          <DialogDescription>
            <span className="font-mono">{submission?.normalized_url}</span> · {submission?.id}. Enter exactly what the competition
            platform shows.
          </DialogDescription>
        </DialogHeader>
        <form id={f("form")} onSubmit={submit} className="grid gap-4" noValidate>
          <div className="grid gap-4 sm:grid-cols-2">
            <FormField id={f("status")} label="Official status">
              <OptionSelect id={f("status")} value={status} onValueChange={(v) => setStatus(v as OfficialStatus)} options={OFFICIAL_STATUS_OPTIONS} />
            </FormField>
            <FormField id={f("at")} label="Decision received at">
              <Input id={f("at")} type="datetime-local" step={1} value={receivedAt} onChange={(e) => setReceivedAt(e.target.value)} className="bg-card" />
            </FormField>
          </div>
          {status === "Rejected" && (
            <FormField id={f("reason")} label="Rejection reason" hint="As stated by the organizers">
              <Input id={f("reason")} value={reason} onChange={(e) => setReason(e.target.value)} className="bg-card" autoFocus />
            </FormField>
          )}
          <FormField id={f("notes")} label="Official notes">
            <Textarea id={f("notes")} value={notes} onChange={(e) => setNotes(e.target.value)} className={textareaClass} />
          </FormField>
          {save.error && (
            <p role="alert" className="rounded-md border border-destructive/30 bg-destructive/5 px-3 py-2 text-sm text-destructive">
              {errorMessage(save.error)}
            </p>
          )}
        </form>
        <DialogFooter>
          <Button type="button" variant="outline" onClick={onClose} disabled={save.isPending}>
            Cancel
          </Button>
          <Button type="submit" form={f("form")} disabled={save.isPending}>
            {save.isPending && <LoaderCircle className="animate-spin" aria-hidden />}
            Save decision
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
