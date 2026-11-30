import { useMutation } from "@tanstack/react-query";
import type { RowSelectionState } from "@tanstack/react-table";
import { CircleX, Plus, SearchX } from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";
import { useNavigate, useSearchParams } from "react-router";

import { BulkActionBar } from "@/components/candidates/BulkActionBar";
import { CandidateFormDialog } from "@/components/candidates/CandidateFormDialog";
import { CandidatesTable } from "@/components/candidates/CandidatesTable";
import { CandidatesToolbar } from "@/components/candidates/CandidatesToolbar";
import { Pagination } from "@/components/candidates/Pagination";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { PageHeader } from "@/components/PageHeader";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { useCandidates, useFacets, useInvalidateResearchData, useTeam } from "@/hooks/queries";
import {
  activeFilterCount,
  parseQuery,
  toApiParams,
  toSearchParams,
  type CandidateQuery,
  type SortField,
} from "@/lib/candidates";
import { errorMessage } from "@/lib/errors";
import { api, type ApiError } from "@/services/api";
import type { Candidate } from "@/types/api";

export default function CandidatesPage() {
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();
  const query = useMemo(() => parseQuery(searchParams), [searchParams]);
  const apiParams = useMemo(() => toApiParams(query), [query]);

  const { data, isPending, isFetching, error, refetch } = useCandidates(apiParams);
  const { data: facets } = useFacets();
  const { data: team = [] } = useTeam();

  const [selection, setSelection] = useState<RowSelectionState>({});
  const [formOpen, setFormOpen] = useState(false);
  const [editing, setEditing] = useState<Candidate | undefined>();
  const [deleting, setDeleting] = useState<Candidate | null>(null);
  const invalidate = useInvalidateResearchData();

  // Selection is per result set; any change of filters/page clears it.
  useEffect(() => setSelection({}), [apiParams]);

  const update = useCallback(
    (patch: Partial<CandidateQuery>) => {
      const resetsPage = Object.keys(patch).some((k) => k !== "page");
      const next = { ...query, ...patch, page: resetsPage ? 1 : (patch.page ?? query.page) };
      setSearchParams(toSearchParams(next), { replace: false });
    },
    [query, setSearchParams],
  );

  const onSort = useCallback(
    (field: SortField) =>
      update(query.sort === field ? { order: query.order === "asc" ? "desc" : "asc" } : { sort: field, order: "desc" }),
    [query.sort, query.order, update],
  );

  const remove = useMutation<void, ApiError, string>({
    mutationFn: (id) => api.candidates.remove(id),
    onSuccess: () => {
      invalidate();
      setDeleting(null);
    },
  });

  const researchers = useMemo(() => {
    const names = new Set([...(facets?.researchers ?? []), ...team.map((m) => m.name)]);
    return [...names].sort((a, b) => a.localeCompare(b));
  }, [facets, team]);
  const categories = facets?.categories ?? [];
  const selectedIds = Object.keys(selection).filter((id) => selection[id]);
  const filtered = activeFilterCount(query) > 0;

  const openEditor = useCallback((candidate?: Candidate) => {
    setEditing(candidate);
    setFormOpen(true);
  }, []);
  const openDetail = useCallback((c: Candidate) => navigate(`/candidates/${c.id}`), [navigate]);
  const askDelete = useCallback(
    (c: Candidate) => {
      remove.reset();
      setDeleting(c);
    },
    [remove],
  );

  return (
    <>
      <PageHeader
        title="Candidates"
        description="Websites under investigation. Internal review is the team's own assessment; official status comes from the competition platform."
        actions={
          <Button onClick={() => openEditor()}>
            <Plus aria-hidden /> Add candidate
          </Button>
        }
      />

      <div className="space-y-3">
        <CandidatesToolbar query={query} onChange={update} categories={categories} researchers={researchers} />

        {selectedIds.length > 0 && (
          <BulkActionBar ids={selectedIds} researchers={team.map((m) => m.name)} categories={categories} onClear={() => setSelection({})} />
        )}

        {isPending && <Skeleton className="h-96 rounded-xl" />}

        {error && !data && (
          <div role="alert" className="flex items-center gap-3 rounded-xl border bg-card p-5 text-sm">
            <CircleX className="size-5 text-destructive" aria-hidden />
            <span className="flex-1">{error.message}</span>
            <Button variant="outline" size="sm" onClick={() => refetch()}>
              Retry
            </Button>
          </div>
        )}

        {data && data.total === 0 && (
          <div className="grid place-items-center rounded-xl border border-dashed bg-card px-6 py-16 text-center">
            <SearchX className="size-8 text-muted-foreground" aria-hidden />
            <p className="mt-3 font-medium">{filtered ? "No candidates match these filters" : "No candidates yet"}</p>
            <p className="mt-1 max-w-sm text-sm text-muted-foreground">
              {filtered
                ? "Try removing a filter or searching for part of the domain."
                : "Add a website you found through a lawful public source, with the evidence that supports it."}
            </p>
            {!filtered && (
              <Button className="mt-4" size="sm" onClick={() => openEditor()}>
                <Plus aria-hidden /> Add candidate
              </Button>
            )}
          </div>
        )}

        {data && data.total > 0 && (
          <>
            <CandidatesTable
              rows={data.items}
              sort={query.sort}
              order={query.order}
              onSort={onSort}
              selection={selection}
              onSelectionChange={setSelection}
              onOpen={openDetail}
              onEdit={openEditor}
              onDelete={askDelete}
              busy={isFetching}
            />
            <Pagination
              page={query.page}
              pageSize={query.page_size}
              total={data.total}
              onPage={(page) => update({ page })}
              onPageSize={(page_size) => update({ page_size })}
            />
          </>
        )}
      </div>

      <CandidateFormDialog open={formOpen} onOpenChange={setFormOpen} candidate={editing} />

      <ConfirmDialog
        open={deleting !== null}
        onOpenChange={(open) => !open && setDeleting(null)}
        title="Delete this candidate?"
        description={
          <>
            <span className="font-mono">{deleting?.normalized_url}</span> and its evidence records will be removed. A backup of
            the data files is kept. Candidates with official submissions cannot be deleted.
          </>
        }
        confirmLabel="Delete candidate"
        pending={remove.isPending}
        error={remove.error ? errorMessage(remove.error) : null}
        onConfirm={() => deleting && remove.mutate(deleting.id)}
      />
    </>
  );
}
