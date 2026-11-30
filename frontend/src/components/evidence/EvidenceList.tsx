import { useMutation } from "@tanstack/react-query";
import { ExternalLink, FileText, LoaderCircle, Paperclip, Pencil, Plus, Trash2 } from "lucide-react";
import { useId, useState } from "react";

import { ConfirmDialog } from "@/components/ConfirmDialog";
import { QualityMeter } from "@/components/StatusBadges";
import { Button } from "@/components/ui/button";
import { useDisplayTimeZone, useInvalidateResearchData } from "@/hooks/queries";
import { errorMessage } from "@/lib/errors";
import { formatDateTime } from "@/lib/format";
import { api, type ApiError } from "@/services/api";
import type { Evidence } from "@/types/api";

import { EvidenceFormDialog } from "./EvidenceFormDialog";

const STORED_PREFIX = "evidence_files/";
const IMAGE = /\.(png|jpe?g|webp|gif)$/i;
const ACCEPT = ".png,.jpg,.jpeg,.webp,.gif,.pdf,.txt";

/** Shows a public-source link without the scheme; opens in a new tab with no referrer. */
export function SourceLink({ url }: { url: string }) {
  return (
    <a
      href={url}
      target="_blank"
      rel="noopener noreferrer nofollow"
      className="inline-flex max-w-full items-center gap-1 break-all text-primary hover:underline"
    >
      {url.replace(/^https?:\/\//i, "")}
      <ExternalLink className="size-3 shrink-0" aria-hidden />
    </a>
  );
}

export function EvidenceList({ candidateId, items }: { candidateId: string; items: Evidence[] }) {
  const headingId = useId();
  const [editing, setEditing] = useState<Evidence | undefined>();
  const [formOpen, setFormOpen] = useState(false);
  const [deleting, setDeleting] = useState<Evidence | null>(null);
  const invalidate = useInvalidateResearchData();

  const remove = useMutation<void, ApiError, string>({
    mutationFn: (id) => api.evidence.remove(id),
    onSuccess: () => {
      invalidate();
      setDeleting(null);
    },
  });

  return (
    <section aria-labelledby={headingId} className="rounded-xl border bg-card p-5 shadow-xs">
      <div className="flex items-center justify-between gap-3">
        <div>
          <h2 id={headingId} className="text-sm font-semibold">
            Evidence <span className="font-normal text-muted-foreground">({items.length})</span>
          </h2>
          <p className="mt-0.5 text-xs text-muted-foreground">Traceable observations from lawful public sources.</p>
        </div>
        <Button
          size="sm"
          variant="outline"
          onClick={() => {
            setEditing(undefined);
            setFormOpen(true);
          }}
        >
          <Plus aria-hidden /> Add evidence
        </Button>
      </div>

      {items.length === 0 ? (
        <p className="mt-6 mb-2 text-center text-sm text-muted-foreground">
          No evidence records yet. Approval requires documented evidence.
        </p>
      ) : (
        <ol className="mt-4 space-y-3">
          {items.map((item) => (
            <EvidenceItem
              key={item.id}
              item={item}
              onEdit={() => {
                setEditing(item);
                setFormOpen(true);
              }}
              onDelete={() => {
                remove.reset();
                setDeleting(item);
              }}
            />
          ))}
        </ol>
      )}

      <EvidenceFormDialog open={formOpen} onOpenChange={setFormOpen} candidateId={candidateId} evidence={editing} />
      <ConfirmDialog
        open={deleting !== null}
        onOpenChange={(open) => !open && setDeleting(null)}
        title="Delete this evidence record?"
        description="The record is removed from evidence.csv (a backup is kept). An attached file stays on disk."
        confirmLabel="Delete evidence"
        pending={remove.isPending}
        error={remove.error ? errorMessage(remove.error) : null}
        onConfirm={() => deleting && remove.mutate(deleting.id)}
      />
    </section>
  );
}

function EvidenceItem({ item, onEdit, onDelete }: { item: Evidence; onEdit: () => void; onDelete: () => void }) {
  const timeZone = useDisplayTimeZone();
  const invalidate = useInvalidateResearchData();
  const upload = useMutation<Evidence, ApiError, File>({
    mutationFn: (file) => api.evidence.upload(item.id, file),
    onSuccess: invalidate,
  });
  const stored = item.file_reference.startsWith(STORED_PREFIX);
  const fileUrl = api.evidence.fileUrl(item.id);

  return (
    <li className="rounded-lg border p-3.5">
      <div className="flex items-start gap-3">
        <div className="min-w-0 flex-1 space-y-1.5">
          <p className="text-sm whitespace-pre-line">{item.description}</p>
          <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-muted-foreground">
            <QualityMeter quality={item.quality} />
            <span className="tabular">{formatDateTime(item.discovered_at, timeZone)}</span>
            {item.researcher && <span>by {item.researcher}</span>}
            <span className="tabular">{item.id}</span>
          </div>
          {item.source_url && (
            <p className="text-xs">
              <span className="text-muted-foreground">Source </span>
              <SourceLink url={item.source_url} />
            </p>
          )}
          {item.investigation_notes && <p className="text-xs whitespace-pre-line text-muted-foreground">{item.investigation_notes}</p>}
          {item.file_reference && !stored && (
            <p className="text-xs text-muted-foreground">
              File reference: <span className="font-mono break-all">{item.file_reference}</span>
            </p>
          )}
        </div>
        <div className="flex shrink-0 gap-1">
          <Button variant="ghost" size="icon-sm" aria-label={`Edit evidence ${item.id}`} onClick={onEdit}>
            <Pencil aria-hidden />
          </Button>
          <Button variant="ghost" size="icon-sm" aria-label={`Delete evidence ${item.id}`} onClick={onDelete}>
            <Trash2 aria-hidden />
          </Button>
        </div>
      </div>

      <div className="mt-3 flex flex-wrap items-end gap-3">
        {stored &&
          (IMAGE.test(item.file_reference) ? (
            <a href={fileUrl} target="_blank" rel="noreferrer" className="block overflow-hidden rounded-md border">
              <img src={fileUrl} alt={`Evidence ${item.id}`} className="h-28 w-auto max-w-56 object-cover" loading="lazy" />
            </a>
          ) : (
            <a href={fileUrl} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1.5 text-xs text-primary hover:underline">
              <FileText className="size-3.5" aria-hidden /> Open attached file
            </a>
          ))}
        <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-md border px-2.5 py-1 text-xs text-muted-foreground hover:bg-accent hover:text-foreground focus-within:ring-[3px] focus-within:ring-ring/40">
          {upload.isPending ? <LoaderCircle className="size-3.5 animate-spin" aria-hidden /> : <Paperclip className="size-3.5" aria-hidden />}
          {stored ? "Replace file" : "Attach screenshot / PDF"}
          <input
            type="file"
            accept={ACCEPT}
            aria-label={`Attach file for ${item.id}`}
            className="sr-only"
            disabled={upload.isPending}
            onChange={(e) => {
              const file = e.target.files?.[0];
              if (file) upload.mutate(file);
              e.target.value = "";
            }}
          />
        </label>
        {upload.isError && <span className="text-xs text-destructive">{errorMessage(upload.error)}</span>}
      </div>
    </li>
  );
}
