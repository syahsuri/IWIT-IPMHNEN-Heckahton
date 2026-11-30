import { useMutation } from "@tanstack/react-query";
import { LoaderCircle } from "lucide-react";
import { useEffect, useId, useState, type FormEvent } from "react";

import { FormField, textareaClass } from "@/components/FormField";
import { OptionSelect } from "@/components/OptionSelect";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { useInvalidateResearchData, useTeam } from "@/hooks/queries";
import { useActor } from "@/hooks/useActor";
import { QUALITIES } from "@/lib/candidates";
import { errorMessage, fieldErrors } from "@/lib/errors";
import { api, type ApiError } from "@/services/api";
import type { Evidence, EvidenceInput, EvidenceQuality } from "@/types/api";

interface FormState {
  description: string;
  source_url: string;
  quality: EvidenceQuality;
  researcher: string;
  discovered_at: string;
  investigation_notes: string;
  file_reference: string;
}

/** ISO timestamp -> value for <input type="datetime-local"> in the browser's zone. */
function toLocalInput(iso: string | undefined): string {
  if (!iso) return "";
  const d = new Date(iso);
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

function fromLocalInput(value: string): string | null {
  return value ? new Date(value).toISOString() : null;
}

function initial(evidence: Evidence | undefined, actor: string): FormState {
  return {
    description: evidence?.description ?? "",
    source_url: evidence?.source_url ?? "",
    quality: evidence?.quality ?? "Weak",
    researcher: evidence?.researcher ?? actor,
    discovered_at: toLocalInput(evidence?.discovered_at),
    investigation_notes: evidence?.investigation_notes ?? "",
    file_reference: evidence?.file_reference ?? "",
  };
}

function toInput(form: FormState): EvidenceInput {
  return {
    description: form.description.trim(),
    source_url: form.source_url.trim(),
    quality: form.quality,
    researcher: form.researcher,
    investigation_notes: form.investigation_notes.trim(),
    file_reference: form.file_reference.trim(),
    discovered_at: fromLocalInput(form.discovered_at),
  };
}

export function EvidenceFormDialog({
  open,
  onOpenChange,
  candidateId,
  evidence,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  candidateId: string;
  evidence?: Evidence;
}) {
  const id = useId();
  const [actor] = useActor();
  const { data: team = [] } = useTeam();
  const [form, setForm] = useState<FormState>(() => initial(evidence, actor));
  const invalidate = useInvalidateResearchData();

  const save = useMutation<Evidence, ApiError, void>({
    mutationFn: () => {
      const input = toInput(form);
      if (!evidence) {
        const { discovered_at, ...rest } = input;
        return api.evidence.create(candidateId, discovered_at ? input : rest);
      }
      const saved = toInput(initial(evidence, actor));
      const diff = Object.fromEntries(
        Object.entries(input).filter(([key, value]) => saved[key as keyof EvidenceInput] !== value),
      ) as Partial<EvidenceInput>;
      return api.evidence.update(evidence.id, diff);
    },
    onSuccess: () => {
      invalidate();
      onOpenChange(false);
    },
  });

  useEffect(() => {
    if (open) {
      setForm(initial(evidence, actor));
      save.reset();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, evidence?.id]);

  const errors = fieldErrors(save.error);
  const set = <K extends keyof FormState>(key: K, value: FormState[K]) => setForm((f) => ({ ...f, [key]: value }));
  const f = (name: string) => `${id}-${name}`;
  const names = team.map((m) => m.name);
  if (form.researcher && !names.includes(form.researcher)) names.push(form.researcher);

  function submit(event: FormEvent) {
    event.preventDefault();
    save.mutate();
  }

  return (
    <Dialog open={open} onOpenChange={(next) => !save.isPending && onOpenChange(next)}>
      <DialogContent className="max-h-[90vh] overflow-y-auto bg-card sm:max-w-xl">
        <DialogHeader>
          <DialogTitle>{evidence ? "Edit evidence" : "Add evidence"}</DialogTitle>
          <DialogDescription>Evidence must come from lawful public sources and stay traceable to where it was found.</DialogDescription>
        </DialogHeader>
        <form id={f("form")} onSubmit={submit} className="grid gap-4" noValidate>
          <FormField id={f("description")} label="Description" required error={errors.description}>
            <Textarea id={f("description")} value={form.description} onChange={(e) => set("description", e.target.value)} className={textareaClass} />
          </FormField>
          <FormField id={f("source")} label="Source URL" error={errors.source_url} hint="The public page where this was observed">
            <Input id={f("source")} type="url" value={form.source_url} onChange={(e) => set("source_url", e.target.value)} placeholder="https://" className="bg-card" />
          </FormField>
          <div className="grid gap-4 sm:grid-cols-3">
            <FormField id={f("quality")} label="Quality">
              <OptionSelect id={f("quality")} value={form.quality} onValueChange={(v) => set("quality", v as EvidenceQuality)} options={QUALITIES.map((q) => ({ value: q, label: q }))} />
            </FormField>
            <FormField id={f("researcher")} label="Researcher">
              <OptionSelect
                id={f("researcher")}
                value={form.researcher}
                onValueChange={(v) => set("researcher", v)}
                options={[{ value: "", label: "Unassigned" }, ...names.map((n) => ({ value: n, label: n }))]}
              />
            </FormField>
            <FormField id={f("discovered")} label="Discovered at" hint={evidence ? undefined : "Defaults to now"} error={errors.discovered_at}>
              <Input id={f("discovered")} type="datetime-local" value={form.discovered_at} onChange={(e) => set("discovered_at", e.target.value)} className="bg-card" />
            </FormField>
          </div>
          <FormField id={f("notes")} label="Investigation notes">
            <Textarea id={f("notes")} value={form.investigation_notes} onChange={(e) => set("investigation_notes", e.target.value)} className={textareaClass} />
          </FormField>
          <FormField id={f("file")} label="File reference" hint="Optional path to a file kept elsewhere. Or attach a screenshot after saving.">
            <Input id={f("file")} value={form.file_reference} onChange={(e) => set("file_reference", e.target.value)} className="bg-card" />
          </FormField>
          {save.error && Object.keys(errors).length === 0 && (
            <p role="alert" className="rounded-md border border-destructive/30 bg-destructive/5 px-3 py-2 text-sm text-destructive">
              {errorMessage(save.error)}
            </p>
          )}
        </form>
        <DialogFooter>
          <Button type="button" variant="outline" onClick={() => onOpenChange(false)} disabled={save.isPending}>
            Cancel
          </Button>
          <Button type="submit" form={f("form")} disabled={save.isPending || !form.description.trim()}>
            {save.isPending && <LoaderCircle className="animate-spin" aria-hidden />}
            Save evidence
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
