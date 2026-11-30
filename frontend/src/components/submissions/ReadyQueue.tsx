import { Check, ClipboardCopy, Send } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router";

import { PriorityLabel, QualityMeter } from "@/components/StatusBadges";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import type { Candidate } from "@/types/api";

/** Candidates the team approved for submission but has not submitted yet. */
export function ReadyQueue({
  items,
  loading,
  onRecord,
}: {
  items: Candidate[] | undefined;
  loading: boolean;
  onRecord: (candidate: Candidate) => void;
}) {
  if (loading && !items) return <Skeleton className="h-48 rounded-xl" />;
  return (
    <div className="space-y-3">
      <p className="text-sm text-muted-foreground">
        Copy the URL, submit it through the official competition form, then record the submission here with the exact time.
      </p>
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
                </p>
              </div>
              <PriorityLabel priority={c.priority} />
              <CopyUrl url={c.normalized_url} />
              <Button size="sm" onClick={() => onRecord(c)} aria-label={`Record submission for ${c.normalized_url}`}>
                <Send aria-hidden /> Record submission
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
        try {
          await navigator.clipboard.writeText(url);
          setCopied(true);
          setTimeout(() => setCopied(false), 1500);
        } catch {
          /* clipboard blocked (non-secure context); user can select the text */
        }
      }}
    >
      {copied ? <Check aria-hidden /> : <ClipboardCopy aria-hidden />}
      {copied ? "Copied" : "Copy URL"}
    </Button>
  );
}
