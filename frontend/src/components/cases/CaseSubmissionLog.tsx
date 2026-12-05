import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { MessageList, Notice, Section } from "@/components/cases/shared";
import { FormField, textareaClass } from "@/components/FormField";
import { OptionSelect } from "@/components/OptionSelect";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { useDisplayTimeZone, useDossiers, useInvalidateCases, useSubmissionLog } from "@/hooks/queries";
import { formatCountdown } from "@/lib/cases";
import { fromLocalInput, nowLocalInput } from "@/lib/datetime";
import { errorMessage, isApiError } from "@/lib/errors";
import { formatDateTime } from "@/lib/format";
import { api, ApiError } from "@/services/api";
import type { Case, SubmissionKind, SubmissionLogEntry } from "@/types/api";

const KINDS: { value: string; label: string }[] = [
  { value: "auto", label: "Automatic (new, or update if already submitted)" },
  { value: "new", label: "New submission" },
  { value: "update", label: "Evidence update" },
];

export function CaseSubmissionLog({ caseData }: { caseData: Case }) {
  const { data: log } = useSubmissionLog(caseData.id);
  const { data: versions } = useDossiers(caseData.id);
  const timeZone = useDisplayTimeZone();
  const invalidate = useInvalidateCases();
  const client = useQueryClient();
  const [version, setVersion] = useState<string | undefined>(undefined);
  const [kind, setKind] = useState("auto");
  const [submittedAt, setSubmittedAt] = useState(nowLocalInput());
  const [platformId, setPlatformId] = useState("");
  const [safeBrowsing, setSafeBrowsing] = useState("");
  const [siteCount, setSiteCount] = useState("");
  const [playStore, setPlayStore] = useState("");
  const [note, setNote] = useState("");
  const [override, setOverride] = useState(false);
  const chosen = version ?? versions?.[0]?.id;

  const record = useMutation<SubmissionLogEntry, ApiError, void>({
    mutationFn: () =>
      api.submissionLog.record({
        case_id: caseData.id,
        dossier_version_id: chosen as string,
        kind: kind === "auto" ? null : (kind as SubmissionKind),
        submitted_at: fromLocalInput(submittedAt),
        platform_submission_id: platformId,
        safe_browsing: safeBrowsing,
        google_site_count: siteCount.trim() === "" ? null : Number(siteCount),
        play_store_status: playStore,
        note,
        override_cooldown: override,
      }),
    onSuccess: () => {
      invalidate();
      void client.invalidateQueries({ queryKey: ["cases", "team-score"] });
      setPlatformId("");
      setNote("");
      setOverride(false);
    },
  });
  const cooldownBlocked = isApiError(record.error, "cooldown_active");
  const status = log?.status;
  const entries = log?.entries ?? [];

  return (
    <div className="grid gap-4 lg:grid-cols-3">
      <Section
        title="Record a submission"
        description="Submit on the official platform yourself, then record it here with the exact dossier version you uploaded. The app never submits."
        className="lg:col-span-1"
      >
        {status && (
          <p className="mb-3 text-xs text-muted-foreground">
            New submissions {status.new_submissions}/{status.full_point_limit}
            {status.cooldown_remaining_seconds > 0 && <> · cooldown {formatCountdown(status.cooldown_remaining_seconds)}</>} · max{" "}
            {status.max_updates_per_submission} evidence updates per submission
          </p>
        )}
        {!versions || versions.length === 0 ? (
          <Notice>Generate a dossier first (Dossier tab).</Notice>
        ) : (
          <form
            className="grid gap-3"
            onSubmit={(e) => {
              e.preventDefault();
              record.mutate();
            }}
          >
            <FormField id="log-version" label="Dossier version uploaded">
              <OptionSelect
                id="log-version"
                value={chosen}
                onValueChange={setVersion}
                options={versions.map((v) => ({ value: v.id, label: `${v.id} (case v${v.case_version})` }))}
              />
            </FormField>
            <FormField id="log-kind" label="Kind">
              <OptionSelect id="log-kind" value={kind} onValueChange={setKind} options={KINDS} />
            </FormField>
            <FormField id="log-time" label="Submitted at (as shown by the platform)">
              <Input id="log-time" type="datetime-local" step="1" value={submittedAt} onChange={(e) => setSubmittedAt(e.target.value)} />
            </FormField>
            <FormField id="log-platform-id" label="Platform submission id" hint="Copy it exactly; leave empty if the platform has not shown one yet.">
              <Input id="log-platform-id" value={platformId} onChange={(e) => setPlatformId(e.target.value)} />
            </FormField>
            <fieldset className="grid gap-3 rounded-md border p-3">
              <legend className="px-1 text-xs font-medium">Baseline (checked by hand, for ACT_* later)</legend>
              <FormField id="log-sb" label="Google Safe Browsing">
                <Input id="log-sb" value={safeBrowsing} onChange={(e) => setSafeBrowsing(e.target.value)} placeholder="not flagged / dangerous" />
              </FormField>
              <FormField id="log-site" label="Google site: result count">
                <Input id="log-site" type="number" min={0} value={siteCount} onChange={(e) => setSiteCount(e.target.value)} />
              </FormField>
              <FormField id="log-play" label="Play Store app status">
                <Input id="log-play" value={playStore} onChange={(e) => setPlayStore(e.target.value)} placeholder="live / removed / none" />
              </FormField>
            </fieldset>
            <FormField id="log-note" label="Note">
              <Textarea id="log-note" className={textareaClass} value={note} onChange={(e) => setNote(e.target.value)} />
            </FormField>
            {record.error && <Notice tone="error">{errorMessage(record.error)}</Notice>}
            {cooldownBlocked && (
              <label className="flex items-start gap-2 text-xs">
                <Checkbox checked={override} onCheckedChange={(v) => setOverride(v === true)} />
                <span>The platform accepted it anyway: record it despite the cooldown.</span>
              </label>
            )}
            {record.data && <MessageList items={record.data.warnings} tone="warning" />}
            <Button type="submit" size="sm" disabled={record.isPending || !chosen}>
              Record submission
            </Button>
          </form>
        )}
      </Section>

      <Section title="Log for this case" className="lg:col-span-2" description="Entries are append-only; only the platform id (once) and the note can be added later.">
        {entries.length === 0 ? (
          <p className="text-sm text-muted-foreground">Nothing recorded for this case.</p>
        ) : (
          <ol className="space-y-3">
            {[...entries].reverse().map((entry) => (
              <LogEntry key={entry.id} entry={entry} timeZone={timeZone} />
            ))}
          </ol>
        )}
      </Section>
    </div>
  );
}

function LogEntry({ entry, timeZone }: { entry: SubmissionLogEntry; timeZone?: string }) {
  const invalidate = useInvalidateCases();
  const [platformId, setPlatformId] = useState("");
  const annotate = useMutation<SubmissionLogEntry, ApiError, void>({
    mutationFn: () => api.submissionLog.annotate(entry.id, { platform_submission_id: platformId }),
    onSuccess: () => {
      invalidate();
      setPlatformId("");
    },
  });
  const baseline = entry.baseline as Record<string, string | number | boolean | null>;
  return (
    <li className="rounded-lg border p-3 text-xs">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="font-medium capitalize">{entry.kind}</span>
        <span className="tabular text-muted-foreground">{formatDateTime(entry.submitted_at, timeZone)}</span>
      </div>
      <p className="mt-1 text-muted-foreground">
        Dossier <span className="font-mono">{entry.dossier_version_id}</span> · recorded by {entry.recorded_by || "—"} · claims {entry.claims.join(", ") || "—"}
      </p>
      <p className="mt-1">
        Platform id:{" "}
        {entry.platform_submission_id ? <span className="font-mono">{entry.platform_submission_id}</span> : <span className="text-muted-foreground">not recorded</span>}
      </p>
      {!entry.platform_submission_id && (
        <form
          className="mt-2 flex gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            if (platformId.trim()) annotate.mutate();
          }}
        >
          <Input aria-label={`Platform id for entry ${entry.id}`} placeholder="Copy from the platform" value={platformId} onChange={(e) => setPlatformId(e.target.value)} />
          <Button type="submit" size="sm" variant="outline" disabled={!platformId.trim() || annotate.isPending}>
            Save id
          </Button>
        </form>
      )}
      {annotate.error && <p className="mt-1 text-destructive">{errorMessage(annotate.error)}</p>}
      <details className="mt-2">
        <summary className="cursor-pointer text-muted-foreground">Baseline</summary>
        <dl className="mt-1 grid grid-cols-2 gap-x-4 gap-y-0.5">
          {Object.entries(baseline)
            .filter(([key]) => key !== "dns")
            .map(([key, value]) => (
              <div key={key} className="contents">
                <dt className="text-muted-foreground">{key}</dt>
                <dd className="break-all">{value === null || value === "" ? "—" : String(value)}</dd>
              </div>
            ))}
        </dl>
      </details>
      {entry.warnings.length > 0 && (
        <div className="mt-2">
          <MessageList items={entry.warnings} tone="warning" />
        </div>
      )}
      {entry.note && <p className="mt-1 whitespace-pre-line">{entry.note}</p>}
    </li>
  );
}
