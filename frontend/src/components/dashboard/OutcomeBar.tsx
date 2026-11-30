import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import type { OutcomeSegment } from "@/lib/dashboard";
import { formatCount, formatPercent } from "@/lib/format";
import { cn } from "@/lib/utils";

/** Parts narrower than this print no in-block label (the legend + tooltip carry it). */
const MIN_LABEL_SHARE = 0.12;

/**
 * Tall segmented bar: one whole (all submissions) split by official outcome.
 * Blocks print their share; the legend lists names and counts.
 */
export function OutcomeBar({ segments, size = "tall" }: { segments: OutcomeSegment[]; size?: "tall" | "thin" }) {
  const total = segments.reduce((sum, s) => sum + s.value, 0);
  const summary = segments.map((s) => `${s.label} ${s.value}`).join(", ");
  const tall = size === "tall";

  if (total === 0) {
    return <div className={cn("rounded-full bg-muted", tall ? "h-7 rounded-md" : "h-2")} aria-label="No submissions" role="img" />;
  }

  return (
    <div role="img" aria-label={`Official outcomes: ${summary}`} className={cn("flex w-full", tall ? "h-7 gap-0.5" : "h-2 gap-px")}>
      {segments
        .filter((s) => s.value > 0)
        .map((s) => (
          <Tooltip key={s.key}>
            <TooltipTrigger asChild>
              <div
                className={cn(
                  "flex h-full min-w-1 items-center overflow-visible transition-opacity hover:opacity-90",
                  tall ? "rounded px-2" : "first:rounded-l-full last:rounded-r-full",
                )}
                style={{ flexGrow: s.value, flexBasis: 0, background: s.color }}
              >
                {tall && s.share >= MIN_LABEL_SHARE && (
                  <span className="text-xs font-medium text-white tabular">{formatPercent(s.share)}</span>
                )}
              </div>
            </TooltipTrigger>
            <TooltipContent>
              {s.label}: {formatCount(s.value)} ({formatPercent(s.share)})
            </TooltipContent>
          </Tooltip>
        ))}
    </div>
  );
}
