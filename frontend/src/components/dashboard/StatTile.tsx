import type { ReactNode } from "react";
import { Link } from "react-router";

import { formatCount } from "@/lib/format";
import { cn } from "@/lib/utils";

export function StatTile({
  label,
  value,
  hint,
  to,
  emphasis,
}: {
  label: string;
  value: number;
  hint?: ReactNode;
  to?: string;
  emphasis?: "warning";
}) {
  const body = (
    <>
      <p className="text-xs text-muted-foreground">{label}</p>
      <p className="mt-1.5 text-2xl font-semibold tracking-tight">{formatCount(value)}</p>
      {hint && <p className={cn("mt-1 text-xs text-muted-foreground", emphasis === "warning" && "text-warning-text")}>{hint}</p>}
    </>
  );
  const classes = "block rounded-lg border bg-card px-4 py-3.5 shadow-xs";
  return to ? (
    <Link to={to} className={cn(classes, "transition-colors hover:border-ring/50 hover:bg-accent/40")}>
      {body}
    </Link>
  ) : (
    <div className={classes}>{body}</div>
  );
}
