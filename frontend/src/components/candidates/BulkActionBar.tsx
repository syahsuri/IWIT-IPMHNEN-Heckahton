import { useMutation } from "@tanstack/react-query";
import { CircleCheck, LoaderCircle, X } from "lucide-react";
import { motion } from "framer-motion";

import { TriageControls } from "@/components/intel/TriageControls";
import { OptionSelect } from "@/components/OptionSelect";
import { Button } from "@/components/ui/button";
import { useInvalidateResearchData } from "@/hooks/queries";
import { INTERNAL_STATUSES, PRIORITIES } from "@/lib/candidates";
import { errorMessage } from "@/lib/errors";
import { api, type ApiError } from "@/services/api";
import type { BulkUpdateResult, CandidateBulkChanges } from "@/types/api";

/** Apply one change to every selected candidate (single all-or-nothing request). */
export function BulkActionBar({
  ids,
  researchers,
  categories,
  onClear,
}: {
  ids: string[];
  researchers: string[];
  categories: string[];
  onClear: () => void;
}) {
  const invalidate = useInvalidateResearchData();
  const bulk = useMutation<BulkUpdateResult, ApiError, CandidateBulkChanges>({
    mutationFn: (changes) => api.candidates.bulk(ids, changes),
    onSuccess: invalidate,
  });

  return (
    <motion.div
      role="toolbar"
      aria-label="Bulk actions"
      initial={{ opacity: 0, y: 6 }}
      animate={{ opacity: 1, y: 0 }}
      className="flex flex-wrap items-center gap-2 rounded-lg border border-ring/40 bg-accent/60 px-3 py-2"
    >
      <span className="text-sm font-medium">{ids.length} selected</span>
      <span className="mx-1 h-4 w-px bg-border" aria-hidden />
      <OptionSelect
        ariaLabel="Assign researcher"
        size="sm"
        className="w-44"
        value={undefined}
        placeholder="Assign researcher…"
        onValueChange={(researcher) => bulk.mutate({ researcher })}
        options={[{ value: "", label: "Unassigned" }, ...researchers.map((r) => ({ value: r, label: r }))]}
        disabled={bulk.isPending}
      />
      <OptionSelect
        ariaLabel="Set category"
        size="sm"
        className="w-40"
        value={undefined}
        placeholder="Set category…"
        onValueChange={(category) => bulk.mutate({ category })}
        options={categories.map((c) => ({ value: c, label: c }))}
        disabled={bulk.isPending || categories.length === 0}
      />
      <OptionSelect
        ariaLabel="Set priority"
        size="sm"
        className="w-36"
        value={undefined}
        placeholder="Set priority…"
        onValueChange={(priority) => bulk.mutate({ priority: priority as CandidateBulkChanges["priority"] })}
        options={PRIORITIES.map((p) => ({ value: p, label: p }))}
        disabled={bulk.isPending}
      />
      <OptionSelect
        ariaLabel="Set review status"
        size="sm"
        className="w-44"
        value={undefined}
        placeholder="Set review status…"
        onValueChange={(status) => bulk.mutate({ internal_status: status as CandidateBulkChanges["internal_status"] })}
        options={INTERNAL_STATUSES.map((s) => ({ value: s, label: s }))}
        disabled={bulk.isPending}
      />
      <span role="status" className="text-xs">
        {bulk.isPending && <LoaderCircle className="size-4 animate-spin text-muted-foreground" aria-label="Saving" />}
        {bulk.isSuccess && (
          <span className="flex items-center gap-1 text-success-text">
            <CircleCheck className="size-3.5" aria-hidden /> Updated {bulk.data.updated}
          </span>
        )}
        {bulk.isError && <span className="text-destructive">{errorMessage(bulk.error)}</span>}
      </span>
      <Button variant="ghost" size="sm" className="ml-auto h-8" onClick={onClear}>
        <X aria-hidden /> Clear selection
      </Button>
      <div className="flex w-full flex-wrap items-center gap-2 border-t border-ring/20 pt-2">
        <span className="text-xs text-muted-foreground">Triage:</span>
        <TriageControls ids={ids} />
      </div>
    </motion.div>
  );
}
