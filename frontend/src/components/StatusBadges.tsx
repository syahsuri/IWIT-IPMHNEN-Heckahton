import { INTERNAL_STATUS_STYLE, QUALITY_LEVEL, SUBMISSION_STATUS_STYLE } from "@/lib/status";
import { cn } from "@/lib/utils";
import type { EvidenceQuality, InternalStatus, Priority, SubmissionStatus } from "@/types/api";

const pill = "inline-flex items-center gap-1.5 whitespace-nowrap rounded-full border px-2 py-0.5 text-xs";

export function InternalStatusBadge({ status }: { status: InternalStatus }) {
  const style = INTERNAL_STATUS_STYLE[status];
  return (
    <span className={cn(pill, "bg-card", style.className)}>
      <span aria-hidden className={cn("size-1.5 rounded-full", style.dot)} />
      {status}
    </span>
  );
}

/** Official status from the competition platform. */
export function SubmissionStatusBadge({ status }: { status: SubmissionStatus }) {
  const style = SUBMISSION_STATUS_STYLE[status];
  if (!style.color) return <span className="text-xs text-muted-foreground">{style.label}</span>;
  return (
    <span className={cn(pill, "bg-card font-medium")}>
      <span aria-hidden className="size-2 rounded-[3px]" style={{ background: style.color }} />
      {style.label}
    </span>
  );
}

export function PriorityLabel({ priority }: { priority: Priority }) {
  return (
    <span className={cn("text-xs", priority === "High" ? "font-semibold text-foreground" : "text-muted-foreground")}>
      {priority}
    </span>
  );
}

/** Three-step meter plus the word, so quality never relies on the bars alone. */
export function QualityMeter({ quality }: { quality: EvidenceQuality | null }) {
  if (!quality) return <span className="text-xs text-muted-foreground">Not rated</span>;
  const level = QUALITY_LEVEL[quality];
  return (
    <span className="inline-flex items-center gap-1.5 text-xs">
      <span aria-hidden className="flex items-end gap-px">
        {[1, 2, 3].map((step) => (
          <span
            key={step}
            className={cn("w-1 rounded-[1px]", step <= level ? "bg-foreground/70" : "bg-border")}
            style={{ height: 4 + step * 3 }}
          />
        ))}
      </span>
      {quality}
    </span>
  );
}

export function DuplicateMarker({ isFirst, firstId }: { isFirst: boolean; firstId: string | null }) {
  return (
    <span
      className="inline-flex items-center rounded border border-warning-border bg-warning-bg px-1.5 py-px text-[11px] font-medium text-warning-text"
      title={isFirst ? "Recorded first; later records share this normalized URL" : `Same normalized URL as ${firstId}, which was recorded first`}
    >
      {isFirst ? "Has internal duplicates" : "Internal duplicate"}
    </span>
  );
}
