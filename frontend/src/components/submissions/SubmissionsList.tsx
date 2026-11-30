import { useMutation } from "@tanstack/react-query";
import { ArrowDown, ArrowUp, CircleX, Pencil, Search, Trash2 } from "lucide-react";
import { useMemo, useState } from "react";
import { Link } from "react-router";

import { Pagination } from "@/components/candidates/Pagination";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { MultiSelectFilter } from "@/components/MultiSelectFilter";
import { OptionSelect } from "@/components/OptionSelect";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { useDisplayTimeZone, useInvalidateResearchData, useSubmissions, useTeam } from "@/hooks/queries";
import { useDebouncedValue } from "@/hooks/useDebouncedValue";
import { errorMessage } from "@/lib/errors";
import { formatDateTime } from "@/lib/format";
import { SUBMISSION_STATUS_STYLE } from "@/lib/status";
import { OFFICIAL_STATUS_OPTIONS } from "@/lib/submissions";
import { cn } from "@/lib/utils";
import { api, type ApiError } from "@/services/api";
import type { OfficialStatus, StatusDecision, Submission } from "@/types/api";

import { DecisionDialog } from "./DecisionDialog";

export function SubmissionsList({ onEdit }: { onEdit: (submission: Submission) => void }) {
  const timeZone = useDisplayTimeZone();
  const { data: team = [] } = useTeam();
  const invalidate = useInvalidateResearchData();
  const [search, setSearch] = useState("");
  const [statuses, setStatuses] = useState<string[]>([]);
  const [people, setPeople] = useState<string[]>([]);
  const [order, setOrder] = useState<"asc" | "desc">("desc");
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(25);
  const [deciding, setDeciding] = useState<{ submission: Submission; status: OfficialStatus } | null>(null);
  const [deleting, setDeleting] = useState<Submission | null>(null);
  const debounced = useDebouncedValue(search.trim(), 300);

  const params = useMemo(() => {
    const p = new URLSearchParams({ page: String(page), page_size: String(pageSize), sort: "submitted_at", order });
    if (debounced) p.set("search", debounced);
    statuses.forEach((s) => p.append("official_status", s));
    people.forEach((s) => p.append("submitted_by", s));
    return p;
  }, [page, pageSize, order, debounced, statuses, people]);
  const { data, isPending, isFetching, error } = useSubmissions(params);

  const quickStatus = useMutation<Submission, ApiError, { id: string; decision: StatusDecision }>({
    mutationFn: ({ id, decision }) => api.submissions.setStatus(id, decision),
    onSuccess: invalidate,
  });
  const remove = useMutation<void, ApiError, string>({
    mutationFn: (id) => api.submissions.remove(id),
    onSuccess: () => {
      invalidate();
      setDeleting(null);
    },
  });

  const changeStatus = (submission: Submission, status: OfficialStatus) => {
    if (status === submission.official_status) return;
    if (status === "Rejected") setDeciding({ submission, status });
    else quickStatus.mutate({ id: submission.id, decision: { official_status: status } });
  };
  const resetPage = <T,>(setter: (v: T) => void) => (v: T) => {
    setter(v);
    setPage(1);
  };

  return (
    <div className="space-y-3">
      <div role="group" aria-label="Submission filters" className="flex flex-wrap items-center gap-2">
        <div className="relative w-full sm:w-64">
          <Search className="pointer-events-none absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-muted-foreground" aria-hidden />
          <input
            type="search"
            aria-label="Search submissions"
            value={search}
            onChange={(e) => {
              setSearch(e.target.value);
              setPage(1);
            }}
            placeholder="Search URL"
            className="h-8 w-full rounded-md border border-input bg-card pr-2 pl-8 text-sm shadow-xs outline-none placeholder:text-muted-foreground focus-visible:border-ring focus-visible:ring-[3px] focus-visible:ring-ring/40"
          />
        </div>
        <MultiSelectFilter label="Official status" options={OFFICIAL_STATUS_OPTIONS} selected={statuses} onChange={resetPage(setStatuses)} />
        <MultiSelectFilter
          label="Submitted by"
          options={team.map((m) => ({ value: m.name, label: m.name }))}
          selected={people}
          onChange={resetPage(setPeople)}
        />
        {quickStatus.isError && <span className="text-xs text-destructive">{errorMessage(quickStatus.error)}</span>}
      </div>

      {isPending && <Skeleton className="h-64 rounded-xl" />}
      {error && !data && (
        <p role="alert" className="flex items-center gap-2 rounded-xl border bg-card p-5 text-sm">
          <CircleX className="size-4 text-destructive" aria-hidden /> {errorMessage(error)}
        </p>
      )}

      {data && (
        <>
          <div className={cn("overflow-x-auto rounded-xl border bg-card shadow-xs transition-opacity", isFetching && "opacity-70")}>
            <table aria-label="Submissions" className="w-full min-w-[980px] text-sm">
              <thead>
                <tr className="border-b text-left text-xs text-muted-foreground">
                  <th scope="col" aria-sort={order === "asc" ? "ascending" : "descending"} className="h-10 px-3 font-medium">
                    <button
                      type="button"
                      className="inline-flex items-center gap-1 text-foreground"
                      onClick={() => setOrder(order === "asc" ? "desc" : "asc")}
                    >
                      Submitted at
                      {order === "asc" ? <ArrowUp className="size-3.5" aria-hidden /> : <ArrowDown className="size-3.5" aria-hidden />}
                    </button>
                  </th>
                  <th scope="col" className="px-3 font-medium">URL</th>
                  <th scope="col" className="px-3 font-medium">Candidate</th>
                  <th scope="col" className="px-3 font-medium">By</th>
                  <th scope="col" className="px-3 font-medium">Official status</th>
                  <th scope="col" className="px-3 font-medium">Decision</th>
                  <th scope="col" className="px-3"><span className="sr-only">Actions</span></th>
                </tr>
              </thead>
              <tbody>
                {data.items.length === 0 && (
                  <tr>
                    <td colSpan={7} className="py-12 text-center text-sm text-muted-foreground">
                      {params.has("search") || statuses.length || people.length
                        ? "No submissions match these filters."
                        : "No submissions recorded yet. Submit on the official form, then record it here."}
                    </td>
                  </tr>
                )}
                {data.items.map((s) => (
                  <tr key={s.id} className="border-b align-top last:border-0 hover:bg-accent/30">
                    <td className="px-3 py-2.5">
                      <p className="tabular whitespace-nowrap">{formatDateTime(s.submitted_at, timeZone)}</p>
                      <p className="tabular text-xs text-muted-foreground">{s.id}</p>
                    </td>
                    <td className="max-w-72 px-3 py-2.5">
                      <p className="truncate font-mono text-[13px] font-medium" title={s.normalized_url}>
                        {s.normalized_url}
                      </p>
                      {s.submitted_url !== s.normalized_url && (
                        <p className="truncate font-mono text-[11px] text-muted-foreground" title={s.submitted_url}>
                          as entered: {s.submitted_url}
                        </p>
                      )}
                    </td>
                    <td className="px-3 py-2.5">
                      {s.candidate_id ? (
                        <Link to={`/candidates/${s.candidate_id}`} className="font-mono text-xs text-primary hover:underline">
                          {s.candidate_id}
                        </Link>
                      ) : (
                        <span className="text-xs text-muted-foreground">Not linked</span>
                      )}
                    </td>
                    <td className="px-3 py-2.5 whitespace-nowrap">{s.submitted_by}</td>
                    <td className="px-3 py-2">
                      <div className="flex items-center gap-2">
                        <span aria-hidden className="size-2.5 shrink-0 rounded-[3px]" style={{ background: SUBMISSION_STATUS_STYLE[s.official_status].color ?? undefined }} />
                        <OptionSelect
                          ariaLabel={`Official status for ${s.normalized_url} (${s.id})`}
                          size="sm"
                          className="w-40"
                          value={s.official_status}
                          onValueChange={(v) => changeStatus(s, v as OfficialStatus)}
                          options={OFFICIAL_STATUS_OPTIONS}
                          disabled={quickStatus.isPending && quickStatus.variables?.id === s.id}
                        />
                      </div>
                    </td>
                    <td className="max-w-64 px-3 py-2.5 text-xs">
                      {s.status_updated_at ? (
                        <p className="tabular text-muted-foreground">{formatDateTime(s.status_updated_at, timeZone)}</p>
                      ) : (
                        <p className="text-muted-foreground">Awaiting decision</p>
                      )}
                      {s.rejection_reason && <p className="mt-0.5">Reason: {s.rejection_reason}</p>}
                      {s.official_notes && <p className="mt-0.5 line-clamp-2 text-muted-foreground">{s.official_notes}</p>}
                    </td>
                    <td className="px-3 py-2 text-right whitespace-nowrap">
                      <Button variant="ghost" size="icon-sm" aria-label={`Edit submission ${s.id}`} onClick={() => onEdit(s)}>
                        <Pencil aria-hidden />
                      </Button>
                      <Button
                        variant="ghost"
                        size="icon-sm"
                        aria-label={`Delete submission ${s.id}`}
                        onClick={() => {
                          remove.reset();
                          setDeleting(s);
                        }}
                      >
                        <Trash2 aria-hidden />
                      </Button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {data.total > 0 && (
            <Pagination
              page={page}
              pageSize={pageSize}
              total={data.total}
              onPage={setPage}
              onPageSize={(size) => {
                setPageSize(size);
                setPage(1);
              }}
            />
          )}
        </>
      )}

      <DecisionDialog submission={deciding?.submission ?? null} initialStatus={deciding?.status} onClose={() => setDeciding(null)} />
      <ConfirmDialog
        open={deleting !== null}
        onOpenChange={(open) => !open && setDeleting(null)}
        title="Delete this submission record?"
        description={`${deleting?.id} (${deleting?.normalized_url}) will be removed from the tracker and the linked candidate's status recalculated. This does not withdraw anything on the official platform. A backup is kept.`}
        confirmLabel="Delete submission"
        pending={remove.isPending}
        error={remove.error ? errorMessage(remove.error) : null}
        onConfirm={() => deleting && remove.mutate(deleting.id)}
      />
    </div>
  );
}
