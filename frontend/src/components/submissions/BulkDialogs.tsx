import { useMutation } from "@tanstack/react-query";
import { LoaderCircle } from "lucide-react";
import { useEffect, useId, useState } from "react";

import { FormField } from "@/components/FormField";
import { OptionSelect } from "@/components/OptionSelect";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { useInvalidateResearchData, useTeam } from "@/hooks/queries";
import { useActor } from "@/hooks/useActor";
import { fromLocalInput } from "@/lib/datetime";
import { errorMessage } from "@/lib/errors";
import { SUBMISSION_STATUS_STYLE } from "@/lib/status";
import { api, type ApiError } from "@/services/api";
import type { OfficialStatus, SubmissionBulkResult } from "@/types/api";

/** One URL per line (or separated by spaces/commas); blank entries dropped. */
export function splitUrls(text: string): string[] {
  return text
    .split(/[\s,;]+/)
    .map((u) => u.trim())
    .filter(Boolean);
}

function Result({ result, verb }: { result: SubmissionBulkResult; verb: string }) {
  return (
    <div role="status" className="space-y-1 rounded-md border bg-muted/40 px-3 py-2 text-xs">
      <p className="font-medium text-success-text">
        {verb} {result.items.length}
        {result.skipped.length > 0 && <span className="text-foreground">, skipped {result.skipped.length}</span>}
      </p>
      {result.skipped.length > 0 && (
        <ul className="max-h-40 space-y-0.5 overflow-y-auto">
          {result.skipped.map((s) => (
            <li key={s.url + s.code}>
              <span className="font-mono">{s.normalized_url ?? s.url}</span> — {s.reason}
              {s.existing_id && <span className="text-muted-foreground"> ({s.existing_id})</span>}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

/** Record several URLs that were just submitted on the official form. */
export function BulkRecordDialog({ open, onOpenChange, initialUrls = "" }: { open: boolean; onOpenChange: (open: boolean) => void; initialUrls?: string }) {
  const id = useId();
  const invalidate = useInvalidateResearchData();
  const { data: team = [] } = useTeam();
  const [actor] = useActor();
  const [text, setText] = useState(initialUrls);
  const [by, setBy] = useState(actor);
  const [at, setAt] = useState("");
  const [allowDuplicate, setAllowDuplicate] = useState(false);
  const save = useMutation<SubmissionBulkResult, ApiError, void>({
    mutationFn: () =>
      api.submissions.bulkCreate({ urls: splitUrls(text), submitted_by: by, submitted_at: fromLocalInput(at), allow_duplicate: allowDuplicate }),
    onSuccess: invalidate,
  });

  useEffect(() => {
    if (open) {
      setText(initialUrls);
      setBy(actor);
      setAt("");
      setAllowDuplicate(false);
      save.reset();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open]);

  const count = splitUrls(text).length;
  return (
    <Dialog open={open} onOpenChange={(next) => !save.isPending && onOpenChange(next)}>
      <DialogContent className="max-h-[90vh] overflow-y-auto bg-card sm:max-w-xl">
        <DialogHeader>
          <DialogTitle>Record several submissions</DialogTitle>
          <DialogDescription>
            For URLs you have just submitted on the official form. They all get the same submission time; URLs the team already
            submitted are skipped.
          </DialogDescription>
        </DialogHeader>
        <div className="grid gap-3">
          <FormField id={`${id}-urls`} label="Submitted URLs" hint="One per line." required>
            <Textarea id={`${id}-urls`} rows={7} value={text} onChange={(e) => setText(e.target.value)} className="max-h-72 font-mono text-xs" />
          </FormField>
          <div className="grid gap-3 sm:grid-cols-2">
            <FormField id={`${id}-by`} label="Submitted by" required>
              <OptionSelect
                id={`${id}-by`}
                ariaLabel="Submitted by"
                value={by || undefined}
                placeholder="Choose a member"
                onValueChange={setBy}
                options={team.map((m) => ({ value: m.name, label: m.name }))}
              />
            </FormField>
            <FormField id={`${id}-at`} label="Submitted at" hint="Leave empty for now (to the second)">
              <Input id={`${id}-at`} type="datetime-local" step={1} value={at} onChange={(e) => setAt(e.target.value)} className="bg-card" />
            </FormField>
          </div>
          <div className="flex items-center gap-2">
            <Checkbox id={`${id}-dup`} checked={allowDuplicate} onCheckedChange={(on) => setAllowDuplicate(on === true)} />
            <Label htmlFor={`${id}-dup`} className="text-sm font-normal">
              Also record URLs the team already submitted (only if they really were submitted again)
            </Label>
          </div>
          {save.isError && (
            <p role="alert" className="text-sm text-destructive">
              {errorMessage(save.error)}
            </p>
          )}
          {save.data && <Result result={save.data} verb="Recorded" />}
        </div>
        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)} disabled={save.isPending}>
            {save.data ? "Close" : "Cancel"}
          </Button>
          <Button onClick={() => save.mutate()} disabled={count === 0 || !by || save.isPending}>
            {save.isPending && <LoaderCircle className="animate-spin" aria-hidden />} Record {count} submission{count === 1 ? "" : "s"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

const STATUSES: OfficialStatus[] = ["Valid", "Rejected", "Duplicate", "Pending"];

/** Apply one official decision to many URLs at once (copied from the official dashboard). */
export function BulkStatusDialog({ open, onOpenChange }: { open: boolean; onOpenChange: (open: boolean) => void }) {
  const id = useId();
  const invalidate = useInvalidateResearchData();
  const [text, setText] = useState("");
  const [status, setStatus] = useState<OfficialStatus>("Valid");
  const [reason, setReason] = useState("");
  const save = useMutation<SubmissionBulkResult, ApiError, void>({
    mutationFn: () => api.submissions.bulkStatus({ urls: splitUrls(text), official_status: status, rejection_reason: reason }),
    onSuccess: invalidate,
  });

  useEffect(() => {
    if (open) {
      setText("");
      setStatus("Valid");
      setReason("");
      save.reset();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open]);

  const count = splitUrls(text).length;
  return (
    <Dialog open={open} onOpenChange={(next) => !save.isPending && onOpenChange(next)}>
      <DialogContent className="max-h-[90vh] overflow-y-auto bg-card sm:max-w-xl">
        <DialogHeader>
          <DialogTitle>Update official statuses</DialogTitle>
          <DialogDescription>
            Paste the URLs the official platform shows with the same decision. Each URL's latest recorded submission is updated.
          </DialogDescription>
        </DialogHeader>
        <div className="grid gap-3">
          <FormField id={`${id}-urls`} label="URLs" hint="One per line." required>
            <Textarea id={`${id}-urls`} rows={7} value={text} onChange={(e) => setText(e.target.value)} className="max-h-72 font-mono text-xs" />
          </FormField>
          <div className="grid gap-3 sm:grid-cols-2">
            <FormField id={`${id}-status`} label="Official status" required>
              <OptionSelect
                id={`${id}-status`}
                ariaLabel="Official status"
                value={status}
                onValueChange={(v) => setStatus(v as OfficialStatus)}
                options={STATUSES.map((s) => ({ value: s, label: SUBMISSION_STATUS_STYLE[s].label }))}
              />
            </FormField>
            {status === "Rejected" && (
              <FormField id={`${id}-reason`} label="Rejection reason">
                <Input id={`${id}-reason`} value={reason} onChange={(e) => setReason(e.target.value)} />
              </FormField>
            )}
          </div>
          {save.isError && (
            <p role="alert" className="text-sm text-destructive">
              {errorMessage(save.error)}
            </p>
          )}
          {save.data && <Result result={save.data} verb="Updated" />}
        </div>
        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)} disabled={save.isPending}>
            {save.data ? "Close" : "Cancel"}
          </Button>
          <Button onClick={() => save.mutate()} disabled={count === 0 || save.isPending}>
            {save.isPending && <LoaderCircle className="animate-spin" aria-hidden />} Update {count} URL{count === 1 ? "" : "s"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
