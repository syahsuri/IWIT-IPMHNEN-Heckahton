import { useMutation } from "@tanstack/react-query";
import { Check, ClipboardCopy, ClipboardList, Send, Undo2, Zap } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router";

import { SiteStatusBadge } from "@/components/intel/IntelBadges";
import { PriorityLabel, QualityMeter } from "@/components/StatusBadges";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { useDisplayTimeZone, useInvalidateResearchData } from "@/hooks/queries";
import { useActor } from "@/hooks/useActor";
import { errorMessage } from "@/lib/errors";
import { formatTime } from "@/lib/format";
import { api, type ApiError } from "@/services/api";
import type { Candidate, Submission } from "@/types/api";

async function copy(text: string): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    return false; /* clipboard blocked (non-secure context); user can select the text */
  }
}

/** Candidates the team approved for submission but has not submitted yet. */
export function ReadyQueue({
  items,
  loading,
  onRecord,
  onBulkRecord,
}: {
  items: Candidate[] | undefined;
  loading: boolean;
  onRecord: (candidate: Candidate) => void;
  onBulkRecord?: (urls: string) => void;
}) {
  const [actor] = useActor();
  const timeZone = useDisplayTimeZone();
  const invalidate = useInvalidateResearchData();
  const [last, setLast] = useState<Submission | null>(null);
  const [copiedAll, setCopiedAll] = useState(false);

  // One click: copy the URL and record the submission at this second, by the current member.
  const quick = useMutation<Submission, ApiError, Candidate>({
    mutationFn: async (c) => {
      await copy(c.normalized_url);
      return api.submissions.create({
        candidate_id: c.id,
        submitted_url: c.normalized_url,
        submitted_by: actor,
        submitted_at: null,
        official_status: "Pending",
        rejection_reason: "",
        official_notes: "",
      });
    },
    onSuccess: (submission) => {
      setLast(submission);
      invalidate();
    },
  });
  const undo = useMutation<void, ApiError, string>({
    mutationFn: (id) => api.submissions.remove(id),
    onSuccess: () => {
      setLast(null);
      invalidate();
    },
  });

  if (loading && !items) return <Skeleton className="h-48 rounded-xl" />;
  const urls = (items ?? []).map((c) => c.normalized_url);

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-sm text-muted-foreground">
          <span className="font-medium text-foreground">Copy + mark submitted</span> copies the URL and records it now under your
          name — paste it into the official form right away. Use <span className="font-medium text-foreground">Record…</span> to
          enter an exact earlier time.
        </p>
        {urls.length > 0 && (
          <div className="flex gap-2">
            <Button
              variant="outline"
              size="sm"
              onClick={async () => {
                if (await copy(urls.join("\n"))) {
                  setCopiedAll(true);
                  setTimeout(() => setCopiedAll(false), 1500);
                }
              }}
            >
              {copiedAll ? <Check aria-hidden /> : <ClipboardList aria-hidden />}
              {copiedAll ? "Copied" : `Copy all ${urls.length}`}
            </Button>
            {onBulkRecord && (
              <Button variant="outline" size="sm" onClick={() => onBulkRecord(urls.join("\n"))}>
                <Send aria-hidden /> Record all…
              </Button>
            )}
          </div>
        )}
      </div>

      {!actor && urls.length > 0 && (
        <p className="rounded-md border border-warning-border bg-warning-bg px-3 py-2 text-xs text-warning-text">
          Choose your name under “Who is working?” in the top bar to use one-click recording.
        </p>
      )}
      <div role="status" className="text-xs">
        {last && (
          <p className="flex flex-wrap items-center gap-2 rounded-md border bg-card px-3 py-2">
            <Check className="size-3.5 text-success-text" aria-hidden />
            <span>
              Recorded <span className="font-mono">{last.normalized_url}</span> ({last.id}) at{" "}
              <span className="tabular">{formatTime(last.submitted_at, timeZone)}</span> — URL copied, paste it into the official form.
            </span>
            <Button size="xs" variant="ghost" disabled={undo.isPending} onClick={() => undo.mutate(last.id)}>
              <Undo2 aria-hidden /> Undo
            </Button>
          </p>
        )}
        {quick.isError && <p className="text-destructive">{errorMessage(quick.error)}</p>}
        {undo.isError && <p className="text-destructive">{errorMessage(undo.error)}</p>}
      </div>

      {!items || items.length === 0 ? (
        <div className="rounded-xl border border-dashed bg-card px-6 py-12 text-center text-sm text-muted-foreground">
          Nothing is queued. Mark reviewed candidates as “Ready to Submit” to queue them.{" "}
          <Link to="/candidates?internal_status=Approved" className="text-primary hover:underline">
            Review approved candidates
          </Link>
        </div>
      ) : (
        <ul aria-label="Ready to submit" className="divide-y rounded-xl border bg-card shadow-xs">
          {items.map((c) => (
            <li key={c.id} className="flex flex-wrap items-center gap-x-4 gap-y-2 px-4 py-3">
              <div className="min-w-0 flex-1 basis-64">
                <p className="truncate font-mono text-[13px] font-medium">{c.normalized_url}</p>
                <p className="mt-0.5 flex flex-wrap items-center gap-x-3 text-xs text-muted-foreground">
                  <Link to={`/candidates/${c.id}`} className="tabular text-primary hover:underline">
                    {c.id}
                  </Link>
                  <span>{c.category}</span>
                  <span>{c.researcher || "Unassigned"}</span>
                  <QualityMeter quality={c.evidence_quality} />
                  {c.site_status && <SiteStatusBadge status={c.site_status} />}
                </p>
              </div>
              <PriorityLabel priority={c.priority} />
              <CopyUrl url={c.normalized_url} />
              <Button
                size="sm"
                variant="outline"
                onClick={() => onRecord(c)}
                aria-label={`Record submission for ${c.normalized_url}`}
              >
                <Send aria-hidden /> Record…
              </Button>
              <Button
                size="sm"
                disabled={!actor || quick.isPending}
                title={actor ? undefined : "Choose “Who is working?” first"}
                onClick={() => quick.mutate(c)}
                aria-label={`Copy and mark ${c.normalized_url} as submitted now`}
              >
                <Zap aria-hidden /> Copy + mark submitted
              </Button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function CopyUrl({ url }: { url: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <Button
      variant="outline"
      size="sm"
      aria-label={`Copy ${url}`}
      onClick={async () => {
        if (await copy(url)) {
          setCopied(true);
          setTimeout(() => setCopied(false), 1500);
        }
      }}
    >
      {copied ? <Check aria-hidden /> : <ClipboardCopy aria-hidden />}
      {copied ? "Copied" : "Copy URL"}
    </Button>
  );
}
