import { useMutation } from "@tanstack/react-query";
import {
  ArrowLeft,
  CircleCheck,
  CircleX,
  FileSpreadsheet,
  LoaderCircle,
  TriangleAlert,
  Upload,
} from "lucide-react";
import { useId, useMemo, useState, type DragEvent } from "react";
import { Link } from "react-router";

import { OptionSelect } from "@/components/OptionSelect";
import { PageHeader } from "@/components/PageHeader";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Label } from "@/components/ui/label";
import { useInvalidateResearchData } from "@/hooks/queries";
import { errorMessage } from "@/lib/errors";
import { formatCount } from "@/lib/format";
import { cn } from "@/lib/utils";
import { api, type ApiError } from "@/services/api";
import type { ImportPreview, ImportResult, ImportRowStatus } from "@/types/api";

const STATUS: Record<ImportRowStatus, { label: string; hint: string; className: string }> = {
  new: { label: "New", hint: "Will be imported", className: "border-outcome-valid/40 text-success-text" },
  update: { label: "Will update", hint: "Newer info from the file is merged into your record", className: "border-primary/40 text-primary" },
  duplicate_existing: { label: "Already recorded", hint: "Nothing new in the file for these", className: "border-warning-border text-warning-text" },
  duplicate_in_file: { label: "Repeated in file", hint: "Skipped unless you include duplicates", className: "border-warning-border text-warning-text" },
  invalid: { label: "Invalid", hint: "Always skipped — fix the file and re-upload", className: "border-destructive/40 text-destructive" },
};
const ORDER: ImportRowStatus[] = ["new", "update", "duplicate_existing", "duplicate_in_file", "invalid"];
const FIELD_LABEL: Record<string, string> = {
  original_url: "URL",
  category: "Category",
  discovery_source: "Discovery source",
  discovery_date: "Discovery date",
  researcher: "Researcher",
  evidence_url: "Evidence URL",
  evidence_notes: "Evidence notes",
  evidence_quality: "Evidence quality",
  internal_status: "Review status",
  priority: "Priority",
  reviewer_notes: "Reviewer notes",
  site_status: "Site status",
  ai_verdict: "AI verdict",
};
const MAX_SHOWN = 500;

export default function CandidateImportPage() {
  const [preview, setPreview] = useState<ImportPreview | null>(null);
  const [result, setResult] = useState<ImportResult | null>(null);
  const invalidate = useInvalidateResearchData();

  const upload = useMutation<ImportPreview, ApiError, File>({
    mutationFn: api.imports.preview,
    onSuccess: setPreview,
  });
  const commit = useMutation<ImportResult, ApiError, { includeDuplicates: boolean; updateExisting: boolean }>({
    mutationFn: ({ includeDuplicates, updateExisting }) => api.imports.commit(preview!.token, includeDuplicates, updateExisting),
    onSuccess: (data) => {
      setResult(data);
      invalidate();
    },
  });

  const reset = () => {
    setPreview(null);
    setResult(null);
    upload.reset();
    commit.reset();
  };

  return (
    <>
      <Link to="/candidates" className="mb-3 inline-flex items-center gap-1 text-xs text-muted-foreground hover:text-foreground">
        <ArrowLeft className="size-3.5" aria-hidden /> Candidates
      </Link>
      <PageHeader
        title="Import candidates"
        description="Bulk-add candidates from a CSV or Excel file. Every row is checked with the same rules as manual entry."
      />

      {result ? (
        <ImportDone result={result} onAgain={reset} />
      ) : preview ? (
        <PreviewView
          preview={preview}
          pending={commit.isPending}
          error={commit.error}
          onCommit={(includeDuplicates, updateExisting) => commit.mutate({ includeDuplicates, updateExisting })}
          onReset={reset}
        />
      ) : (
        <UploadStep onFile={(file) => upload.mutate(file)} pending={upload.isPending} error={upload.error} />
      )}
    </>
  );
}

function UploadStep({ onFile, pending, error }: { onFile: (file: File) => void; pending: boolean; error: ApiError | null }) {
  const id = useId();
  const [dragging, setDragging] = useState(false);
  const onDrop = (event: DragEvent) => {
    event.preventDefault();
    setDragging(false);
    const file = event.dataTransfer.files?.[0];
    if (file) onFile(file);
  };

  return (
    <div className="grid gap-4 lg:grid-cols-3">
      <div className="lg:col-span-2">
        <label
          htmlFor={id}
          onDragOver={(e) => {
            e.preventDefault();
            setDragging(true);
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={onDrop}
          className={cn(
            "flex min-h-56 cursor-pointer flex-col items-center justify-center gap-3 rounded-xl border-2 border-dashed bg-card p-8 text-center transition-colors",
            dragging ? "border-primary bg-accent/50" : "hover:border-ring/60 hover:bg-accent/30",
          )}
        >
          {pending ? (
            <LoaderCircle className="size-8 animate-spin text-muted-foreground" aria-hidden />
          ) : (
            <Upload className="size-8 text-muted-foreground" aria-hidden />
          )}
          <span className="font-medium">{pending ? "Checking the file…" : "Choose a CSV or Excel file"}</span>
          <span className="text-sm text-muted-foreground">or drop it here · .csv or .xlsx · up to 5 MB / 5,000 rows</span>
          <input
            id={id}
            type="file"
            accept=".csv,.xlsx,text/csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            className="sr-only"
            disabled={pending}
            onChange={(e) => {
              const file = e.target.files?.[0];
              if (file) onFile(file);
              e.target.value = "";
            }}
          />
        </label>
        {error && (
          <p role="alert" className="mt-3 flex items-start gap-2 rounded-md border border-destructive/30 bg-destructive/5 px-3 py-2 text-sm text-destructive">
            <CircleX className="mt-0.5 size-4 shrink-0" aria-hidden /> {errorMessage(error)}
          </p>
        )}
      </div>
      <div className="space-y-3 rounded-xl border bg-card p-5 text-sm shadow-xs">
        <p className="font-medium">How it works</p>
        <ol className="list-decimal space-y-1.5 pl-4 text-muted-foreground">
          <li>Upload a file with one candidate per row and a URL column.</li>
          <li>Review the preview: new rows, ones already recorded, repeats and invalid rows.</li>
          <li>Confirm. A backup of the data files is taken before anything is written.</li>
        </ol>
        <p className="text-muted-foreground">Nothing is saved until you confirm the import.</p>
        <div className="flex flex-wrap gap-2 pt-1">
          <Button asChild variant="outline" size="sm">
            <a href={api.imports.templateUrl("xlsx")} download>
              <FileSpreadsheet aria-hidden /> Excel template
            </a>
          </Button>
          <Button asChild variant="outline" size="sm">
            <a href={api.imports.templateUrl("csv")} download>
              CSV template
            </a>
          </Button>
        </div>
        <p className="text-xs text-muted-foreground">
          IWIT exports can be re-imported. Columns such as Normalized URL or Submission status are recalculated, not imported.
        </p>
      </div>
      <div className="space-y-2 rounded-xl border bg-card p-5 text-sm shadow-xs lg:col-span-3">
        <p className="font-medium">Working with a teammate?</p>
        <ol className="list-decimal space-y-1 pl-4 text-muted-foreground">
          <li>Each of you downloads your own candidates with the button below and sends the file to the other.</li>
          <li>Import the file you received here. New URLs are added; for URLs you both have, newer information is merged in
            (empty fields filled, the more recent edit wins, a decided review status is never reset to New, latest site check and AI
            result kept).</li>
          <li>Repeat whenever you like — importing the same file twice changes nothing.</li>
        </ol>
        <Button asChild variant="outline" size="sm">
          <a href={api.reports.url("candidates", "csv")} download>
            <FileSpreadsheet aria-hidden /> Export my candidates (CSV)
          </a>
        </Button>
      </div>
    </div>
  );
}

function PreviewView({
  preview,
  pending,
  error,
  onCommit,
  onReset,
}: {
  preview: ImportPreview;
  pending: boolean;
  error: ApiError | null;
  onCommit: (includeDuplicates: boolean, updateExisting: boolean) => void;
  onReset: () => void;
}) {
  const summaryId = useId();
  const includeId = useId();
  const updateId = useId();
  const [includeDuplicates, setIncludeDuplicates] = useState(false);
  const [updateExisting, setUpdateExisting] = useState(true);
  const [show, setShow] = useState<string>("all");
  const { counts } = preview;
  const updates = updateExisting ? (counts.update ?? 0) : 0;
  const importable =
    counts.new + (includeDuplicates ? (updateExisting ? 0 : (counts.update ?? 0) + counts.duplicate_existing) + counts.duplicate_in_file : 0);
  const rows = useMemo(
    () => (show === "all" ? preview.rows : preview.rows.filter((r) => r.status === show)),
    [preview.rows, show],
  );

  return (
    <div className="space-y-4">
      <section aria-labelledby={summaryId} className="rounded-xl border bg-card p-5 shadow-xs">
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <h2 id={summaryId} className="text-sm font-semibold">
            Import summary
          </h2>
          <p className="text-xs text-muted-foreground">
            {preview.file_name}
            {preview.sheet ? ` · sheet “${preview.sheet}”` : ""} · {formatCount(preview.total_rows)} rows
          </p>
        </div>
        <dl className="mt-4 grid grid-cols-2 gap-3 md:grid-cols-5">
          {ORDER.map((status) => (
            <div key={status} className={cn("rounded-lg border px-3 py-2.5", STATUS[status].className)}>
              <dt className="text-xs font-medium">{STATUS[status].label}</dt>
              <dd className="mt-1 text-2xl font-semibold text-foreground">{formatCount(counts[status] ?? 0)}</dd>
              <p className="text-[11px] text-muted-foreground">{STATUS[status].hint}</p>
            </div>
          ))}
        </dl>

        <div className="mt-4">
          <p className="text-xs font-medium text-muted-foreground">Columns</p>
          <ul className="mt-1.5 flex flex-wrap gap-1.5 text-xs">
            {preview.columns.map((c) => (
              <li key={c.column} className={cn("rounded border px-2 py-0.5", !c.field && "text-muted-foreground")} title={c.note}>
                {c.column}
                {c.field ? <span className="text-muted-foreground"> → {FIELD_LABEL[c.field] ?? c.field}</span> : <span> ({c.note.replace("ignored: ", "ignored, ")})</span>}
              </li>
            ))}
          </ul>
        </div>

        <div className="mt-5 flex flex-wrap items-center gap-3 border-t pt-4">
          <div className="flex items-center gap-2">
            <Checkbox id={updateId} checked={updateExisting} onCheckedChange={(on) => setUpdateExisting(on === true)} />
            <Label htmlFor={updateId} className="text-sm font-normal">
              Merge newer info into candidates I already have
            </Label>
          </div>
          <div className="flex items-center gap-2">
            <Checkbox id={includeId} checked={includeDuplicates} onCheckedChange={(on) => setIncludeDuplicates(on === true)} />
            <Label htmlFor={includeId} className="text-sm font-normal">
              Also import rows already recorded or repeated (flagged as internal duplicates)
            </Label>
          </div>
          <div className="ml-auto flex gap-2">
            <Button variant="outline" onClick={onReset} disabled={pending}>
              Upload a different file
            </Button>
            <Button onClick={() => onCommit(includeDuplicates, updateExisting)} disabled={pending || importable + updates === 0}>
              {pending && <LoaderCircle className="animate-spin" aria-hidden />}
              Import {importable} new{updates ? `, update ${updates}` : ""}
            </Button>
          </div>
        </div>
        {error && (
          <p role="alert" className="mt-3 rounded-md border border-destructive/30 bg-destructive/5 px-3 py-2 text-sm text-destructive">
            {errorMessage(error)}
          </p>
        )}
      </section>

      <div className="flex items-center justify-between gap-3">
        <p className="text-sm text-muted-foreground">
          Showing {formatCount(Math.min(rows.length, MAX_SHOWN))} of {formatCount(rows.length)} rows
        </p>
        <OptionSelect
          ariaLabel="Show rows"
          size="sm"
          className="w-48"
          value={show}
          onValueChange={setShow}
          options={[{ value: "all", label: "All rows" }, ...ORDER.map((s) => ({ value: s, label: STATUS[s].label }))]}
        />
      </div>

      <div className="overflow-x-auto rounded-xl border bg-card shadow-xs">
        <table aria-label="Import preview" className="w-full min-w-[960px] text-sm">
          <thead>
            <tr className="border-b text-left text-xs text-muted-foreground">
              <th scope="col" className="h-10 px-3 font-medium">Row</th>
              <th scope="col" className="px-3 font-medium">Result</th>
              <th scope="col" className="px-3 font-medium">URL</th>
              <th scope="col" className="px-3 font-medium">Category</th>
              <th scope="col" className="px-3 font-medium">Researcher</th>
              <th scope="col" className="px-3 font-medium">Review status</th>
              <th scope="col" className="px-3 font-medium">Priority</th>
              <th scope="col" className="px-3 font-medium">Notes</th>
            </tr>
          </thead>
          <tbody>
            {rows.slice(0, MAX_SHOWN).map((row) => (
              <tr key={row.row} className="border-b align-top last:border-0">
                <td className="tabular px-3 py-2.5 text-muted-foreground">{row.row}</td>
                <td className="px-3 py-2.5">
                  <span className={cn("inline-block rounded border px-1.5 py-px text-[11px] font-medium whitespace-nowrap", STATUS[row.status].className)}>
                    {STATUS[row.status].label}
                  </span>
                </td>
                <td className="max-w-80 px-3 py-2.5">
                  <p className="truncate font-mono text-[13px]" title={row.original_url}>
                    {row.normalized_url ?? row.original_url}
                  </p>
                  {row.normalized_url && row.normalized_url !== row.original_url && (
                    <p className="truncate font-mono text-[11px] text-muted-foreground">{row.original_url}</p>
                  )}
                </td>
                <td className="px-3 py-2.5">{row.values.category ?? "—"}</td>
                <td className="px-3 py-2.5">{row.values.researcher || <span className="text-muted-foreground">—</span>}</td>
                <td className="px-3 py-2.5 whitespace-nowrap">{row.values.internal_status ?? "New"}</td>
                <td className="px-3 py-2.5">{row.values.priority ?? "Medium"}</td>
                <td className="max-w-96 px-3 py-2.5 text-xs">
                  {row.errors.map((e) => (
                    <p key={e.field + e.message} className="flex items-start gap-1 text-destructive">
                      <CircleX className="mt-px size-3.5 shrink-0" aria-hidden />
                      <span>
                        <span className="font-medium">{FIELD_LABEL[e.field] ?? e.field}: </span>
                        <span>{e.message}</span>
                      </span>
                    </p>
                  ))}
                  {row.existing_id && (
                    <p>
                      Recorded as{" "}
                      <Link to={`/candidates/${row.existing_id}`} className="font-mono text-primary hover:underline">
                        {row.existing_id}
                      </Link>
                    </p>
                  )}
                  {row.first_row && <p>Same as row {row.first_row}</p>}
                  {row.changes?.map((c) => (
                    <p key={c.field} className="text-primary">
                      <span className="font-medium">{FIELD_LABEL[c.field] ?? c.field}: </span>
                      {c.old || "—"} → {c.new || "—"}
                    </p>
                  ))}
                  {row.warnings.map((w) => (
                    <p key={w} className="flex items-start gap-1 text-warning-text">
                      <TriangleAlert className="mt-px size-3.5 shrink-0" aria-hidden /> {w}
                    </p>
                  ))}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function ImportDone({ result, onAgain }: { result: ImportResult; onAgain: () => void }) {
  return (
    <div className="rounded-xl border bg-card p-6 shadow-xs">
      <p className="flex items-center gap-2 text-lg font-semibold">
        <CircleCheck className="size-5 text-success-text" aria-hidden />
        {formatCount(result.created)} candidates imported{result.updated ? `, ${formatCount(result.updated)} updated` : ""}
      </p>
      <p className="mt-1 text-sm text-muted-foreground">
        From {result.file_name}.{result.unchanged ? ` ${formatCount(result.unchanged)} already up to date.` : ""} Skipped{" "}
        {formatCount(result.skipped_duplicates)} duplicate and{" "}
        {formatCount(result.skipped_invalid)} invalid rows. A backup of the candidates file was taken before writing.
      </p>
      <div className="mt-4 flex gap-2">
        <Button asChild>
          <Link to="/candidates">View candidates</Link>
        </Button>
        <Button variant="outline" onClick={onAgain}>
          Import another file
        </Button>
      </div>
    </div>
  );
}
