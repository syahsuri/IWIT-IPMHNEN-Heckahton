import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Download, FileText } from "lucide-react";
import { useState } from "react";

import { MessageList, Notice, Section } from "@/components/cases/shared";
import { FormField } from "@/components/FormField";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { Switch } from "@/components/ui/switch";
import { useDisplayTimeZone, useDossiers } from "@/hooks/queries";
import { CHECK_CLASS, CHECK_LABEL, formatBytes } from "@/lib/cases";
import { fromLocalInput, nowLocalInput } from "@/lib/datetime";
import { errorMessage } from "@/lib/errors";
import { formatDateTime } from "@/lib/format";
import { cn } from "@/lib/utils";
import { api, ApiError } from "@/services/api";
import type { Case, DossierVersion, PresubmitResult } from "@/types/api";

export function CaseDossier({ caseData }: { caseData: Case }) {
  return (
    <div className="grid gap-4 xl:grid-cols-2">
      <DossierCard caseData={caseData} />
      <PresubmitCard caseData={caseData} />
    </div>
  );
}

function DossierCard({ caseData }: { caseData: Case }) {
  const client = useQueryClient();
  const timeZone = useDisplayTimeZone();
  const { data: versions, isPending } = useDossiers(caseData.id);
  const generate = useMutation<DossierVersion, ApiError, void>({
    mutationFn: () => api.cases.generateDossier(caseData.id),
    onSuccess: () => void client.invalidateQueries({ queryKey: ["case", caseData.id] }),
  });
  const latest = versions?.[0];
  const stale = latest !== undefined && latest.case_version !== caseData.version;
  return (
    <Section
      title="Dossier PDF + claims.json"
      description="Generated from the case (Lampiran D order). evidence_page values come from the real layout. Every version is archived and never overwritten."
      actions={
        <Button size="sm" onClick={() => generate.mutate()} disabled={generate.isPending}>
          <FileText aria-hidden /> {generate.isPending ? "Generating…" : "Generate dossier"}
        </Button>
      }
    >
      <div className="space-y-3">
        {generate.error && <Notice tone="error">{errorMessage(generate.error)}</Notice>}
        {generate.data && (
          <>
            <Notice tone="info">
              Generated {generate.data.id}: {generate.data.pages} page(s), {formatBytes(generate.data.size)}.
            </Notice>
            <MessageList items={generate.data.validation.errors} tone="error" />
            <MessageList items={generate.data.validation.warnings} tone="warning" />
          </>
        )}
        {stale && <Notice>The case changed after the latest dossier (v{latest.case_version} → v{caseData.version}). Generate a new one before submitting.</Notice>}
        {isPending ? (
          <Skeleton className="h-20" />
        ) : !versions || versions.length === 0 ? (
          <p className="text-sm text-muted-foreground">No dossier generated yet.</p>
        ) : (
          <ul className="divide-y rounded-md border text-xs">
            {versions.map((v) => (
              <li key={v.id} className="flex flex-wrap items-center justify-between gap-2 px-3 py-2">
                <div className="min-w-0">
                  <p className="font-mono font-medium">{v.id}</p>
                  <p className="text-muted-foreground">
                    {formatDateTime(v.generated_at, timeZone)} · {v.generated_by || "—"} · case v{v.case_version} · {v.pages} p · {formatBytes(v.size)}
                    {v.validation.errors.length > 0 && <span className="text-destructive"> · {v.validation.errors.length} error(s)</span>}
                  </p>
                </div>
                <div className="flex gap-1">
                  <Button asChild size="sm" variant="outline">
                    <a href={api.cases.dossierPdfUrl(caseData.id, v.id)} download>
                      <Download aria-hidden /> PDF
                    </a>
                  </Button>
                  <Button asChild size="sm" variant="outline">
                    <a href={api.cases.dossierClaimsUrl(caseData.id, v.id)} download>
                      <Download aria-hidden /> claims.json
                    </a>
                  </Button>
                </div>
              </li>
            ))}
          </ul>
        )}
      </div>
    </Section>
  );
}

function PresubmitCard({ caseData }: { caseData: Case }) {
  const [planned, setPlanned] = useState(nowLocalInput());
  const [recheck, setRecheck] = useState(false);
  const run = useMutation<PresubmitResult, ApiError, void>({
    mutationFn: () => api.cases.presubmit(caseData.id, { planned_submit_at: fromLocalInput(planned), recheck_site: recheck }),
  });
  const result = run.data;
  return (
    <Section title="Pre-submit checklist" description="Lampiran C (C1–C12) plus time, category and cluster checks. Run it right before submitting.">
      <form
        className="grid gap-3 sm:grid-cols-2"
        onSubmit={(e) => {
          e.preventDefault();
          run.mutate();
        }}
      >
        <FormField id="presubmit-time" label="Planned submit time">
          <Input id="presubmit-time" type="datetime-local" step="1" value={planned} onChange={(e) => setPlanned(e.target.value)} />
        </FormField>
        <div className="flex items-center gap-2 self-end pb-2 text-xs">
          <Switch id="presubmit-recheck" checked={recheck} onCheckedChange={setRecheck} />
          <label htmlFor="presubmit-recheck">Re-check the seed now (one passive GET)</label>
        </div>
        <div className="sm:col-span-2">
          <Button type="submit" size="sm" disabled={run.isPending}>
            {run.isPending ? "Checking…" : "Run checklist"}
          </Button>
        </div>
      </form>
      {run.error && (
        <div className="mt-3">
          <Notice tone="error">{errorMessage(run.error)}</Notice>
        </div>
      )}
      {result && (
        <div className="mt-4 space-y-3">
          <p className={cn("text-sm font-medium", result.ok ? "text-success-text" : "text-destructive")}>
            {result.ok ? "No blocking problem" : `${result.errors} blocking problem(s)`}
            {result.warnings > 0 && <span className="text-warning-text"> · {result.warnings} warning(s)</span>}
          </p>
          <ul className="divide-y rounded-md border text-xs">
            {result.items.map((item) => (
              <li key={item.id} className="grid grid-cols-[3rem_4.5rem_1fr] gap-2 px-3 py-2">
                <span className="font-mono">{item.id}</span>
                <span className={cn("font-medium", CHECK_CLASS[item.status])}>{CHECK_LABEL[item.status]}</span>
                <div className="min-w-0">
                  <p>{item.label}</p>
                  {item.detail && <p className="mt-0.5 break-words text-muted-foreground">{item.detail}</p>}
                </div>
              </li>
            ))}
          </ul>
          <p className="text-xs text-muted-foreground">{result.reminder}</p>
        </div>
      )}
    </Section>
  );
}
