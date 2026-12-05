import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useId, type ReactNode } from "react";

import { queryKeys, useInvalidateCases } from "@/hooks/queries";
import { CASE_STATUS_DOT, CASE_STATUS_LABEL } from "@/lib/cases";
import { cn } from "@/lib/utils";
import { api, ApiError } from "@/services/api";
import type { Case, CaseStatus, CaseUpdateInput } from "@/types/api";

export function Section({
  title,
  description,
  actions,
  children,
  className,
}: {
  title: string;
  description?: ReactNode;
  actions?: ReactNode;
  children: ReactNode;
  className?: string;
}) {
  const id = useId();
  return (
    <section aria-labelledby={id} className={cn("min-w-0 rounded-xl border bg-card p-5 shadow-xs", className)}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <h2 id={id} className="text-sm font-semibold">
            {title}
          </h2>
          {description && <p className="mt-0.5 text-xs text-muted-foreground">{description}</p>}
        </div>
        {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
      </div>
      <div className="mt-4">{children}</div>
    </section>
  );
}

export function CaseStatusBadge({ status }: { status: CaseStatus }) {
  return (
    <span className="inline-flex items-center gap-1.5 rounded-full border bg-card px-2 py-0.5 text-xs whitespace-nowrap">
      <span aria-hidden className={cn("size-1.5 rounded-full", CASE_STATUS_DOT[status])} />
      {CASE_STATUS_LABEL[status]}
    </span>
  );
}

export function Notice({ tone = "warning", children }: { tone?: "warning" | "error" | "info"; children: ReactNode }) {
  return (
    <div
      className={cn(
        "rounded-lg border px-3 py-2 text-xs",
        tone === "warning" && "border-warning-border bg-warning-bg text-warning-text",
        tone === "error" && "border-destructive/40 bg-destructive/5 text-destructive",
        tone === "info" && "bg-muted/60 text-muted-foreground",
      )}
    >
      {children}
    </div>
  );
}

export function MessageList({ items, tone }: { items: string[]; tone: "warning" | "error" }) {
  if (items.length === 0) return null;
  return (
    <Notice tone={tone}>
      <ul className="list-disc space-y-0.5 pl-4">
        {items.map((item) => (
          <li key={item}>{item}</li>
        ))}
      </ul>
    </Notice>
  );
}

/** PATCH a case with optimistic locking (sends the version the user saw). */
export function useCaseUpdate(caseData: Case) {
  const client = useQueryClient();
  const invalidate = useInvalidateCases();
  return useMutation<Case, ApiError, CaseUpdateInput>({
    mutationFn: (changes) => api.cases.update(caseData.id, { ...changes, version: caseData.version }),
    onSuccess: (updated) => {
      client.setQueryData(queryKeys.case(caseData.id), updated);
      invalidate();
    },
  });
}

export function conflictHint(error: ApiError | null): string | null {
  if (!error) return null;
  return error.status === 409 ? `${error.message} Reload the page to see the latest version, then redo your change.` : error.message;
}
