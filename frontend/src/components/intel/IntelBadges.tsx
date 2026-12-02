import { cn } from "@/lib/utils";
import type { AIVerdict, SiteStatus } from "@/types/api";

const pill = "inline-flex items-center gap-1.5 whitespace-nowrap rounded-full border bg-card px-2 py-0.5 text-xs";

export const SITE_STATUS_STYLE: Record<SiteStatus, { dot: string; hint: string }> = {
  Live: { dot: "bg-outcome-valid", hint: "The front page answered with content" },
  Redirected: { dot: "bg-outcome-pending", hint: "Sends visitors to another domain (a candidate too)" },
  Protected: { dot: "bg-[#f2a600]", hint: "Behind a bot challenge; open it manually to see the content" },
  Blocked: { dot: "bg-outcome-duplicate", hint: "An ISP / Komdigi block page was served" },
  Parked: { dot: "bg-muted-foreground/50", hint: "Parked or for-sale page" },
  Down: { dot: "bg-muted-foreground/30", hint: "No answer (DNS, connection or server error)" },
  Error: { dot: "bg-muted-foreground/30", hint: "Answered with an HTTP error" },
};

/** Result of the latest passive site check. */
export function SiteStatusBadge({ status }: { status: SiteStatus | null }) {
  if (!status) return <span className="text-xs text-muted-foreground">Not checked</span>;
  const style = SITE_STATUS_STYLE[status];
  return (
    <span className={pill} title={style.hint}>
      <span aria-hidden className={cn("size-1.5 rounded-full", style.dot)} />
      {status}
    </span>
  );
}

const VERDICT_STYLE: Record<AIVerdict, string> = {
  "Likely illegal": "bg-primary",
  Uncertain: "bg-[#f2a600]",
  "Likely legal": "bg-muted-foreground/40",
};

/** The AI assistant's advisory opinion, with its confidence. */
export function AIVerdictBadge({ verdict, confidence }: { verdict: AIVerdict | null; confidence?: number | null }) {
  if (!verdict) return <span className="text-xs text-muted-foreground">Not assessed</span>;
  return (
    <span className={cn(pill, verdict === "Likely illegal" && "font-medium")} title="AI suggestion - not a decision">
      <span aria-hidden className={cn("size-1.5 rounded-full", VERDICT_STYLE[verdict])} />
      {verdict}
      {confidence != null && <span className="tabular text-muted-foreground">{confidence}%</span>}
    </span>
  );
}
