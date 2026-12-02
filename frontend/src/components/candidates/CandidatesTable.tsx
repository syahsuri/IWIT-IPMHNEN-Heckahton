import {
  createColumnHelper,
  rowSelectionFeature,
  tableFeatures,
  useTable,
  type RowSelectionState,
} from "@tanstack/react-table";
import { ArrowDown, ArrowUp, ArrowUpDown, MoreHorizontal } from "lucide-react";
import { useMemo } from "react";
import { Link } from "react-router";

import {
  DuplicateMarker,
  InternalStatusBadge,
  PriorityLabel,
  QualityMeter,
  SubmissionStatusBadge,
} from "@/components/StatusBadges";
import { AIVerdictBadge, SiteStatusBadge } from "@/components/intel/IntelBadges";
import { Checkbox } from "@/components/ui/checkbox";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import type { SortField, SortOrder } from "@/lib/candidates";
import { formatDay } from "@/lib/format";
import { cn } from "@/lib/utils";
import type { Candidate } from "@/types/api";

const label = (c: Candidate) => `${c.normalized_url} (${c.id})`;

// Paging and sorting happen on the server; the table only owns row selection.
const features = tableFeatures({ rowSelectionFeature });
const column = createColumnHelper<typeof features, Candidate>();
const SORTABLE = new Set<string>([
  "domain",
  "category",
  "researcher",
  "internal_status",
  "priority",
  "submission_status",
  "discovery_date",
  "site_status",
  "ai_confidence",
]);

export function CandidatesTable({
  rows,
  sort,
  order,
  onSort,
  selection,
  onSelectionChange,
  onOpen,
  onEdit,
  onDelete,
  busy,
}: {
  rows: Candidate[];
  sort: SortField;
  order: SortOrder;
  onSort: (field: SortField) => void;
  selection: RowSelectionState;
  onSelectionChange: (selection: RowSelectionState) => void;
  onOpen: (candidate: Candidate) => void;
  onEdit: (candidate: Candidate) => void;
  onDelete: (candidate: Candidate) => void;
  busy?: boolean;
}) {
  const columns = useMemo(
    () => [
      column.display({
        id: "select",
        header: ({ table }) => (
          <Checkbox
            aria-label="Select all on this page"
            checked={table.getIsAllRowsSelected() ? true : table.getIsSomeRowsSelected() ? "indeterminate" : false}
            onCheckedChange={(on) => table.toggleAllRowsSelected(on === true)}
          />
        ),
        cell: ({ row }) => (
          <Checkbox
            aria-label={`Select ${label(row.original)}`}
            checked={row.getIsSelected()}
            onCheckedChange={(on) => row.toggleSelected(on === true)}
          />
        ),
      }),
      column.display({
        id: "domain",
        header: "Website",
        cell: ({ row: { original: c } }) => (
          <div className="max-w-[22rem] min-w-0">
            <Link
              to={`/candidates/${c.id}`}
              className="block truncate font-mono text-[13px] font-medium text-foreground hover:text-primary hover:underline"
              title={c.original_url}
            >
              {c.normalized_url}
            </Link>
            <div className="mt-0.5 flex items-center gap-2 text-xs text-muted-foreground">
              <span className="tabular">{c.id}</span>
              {c.duplicate.is_duplicate && <DuplicateMarker isFirst={c.duplicate.is_first} firstId={c.duplicate.first_record_id} />}
            </div>
          </div>
        ),
      }),
      column.display({
        id: "category",
        header: "Category",
        cell: ({ row }) => <span className="text-sm whitespace-nowrap">{row.original.category}</span>,
      }),
      column.display({
        id: "researcher",
        header: "Researcher",
        cell: ({ row }) =>
          row.original.researcher ? (
            <span className="text-sm">{row.original.researcher}</span>
          ) : (
            <span className="text-xs text-muted-foreground">Unassigned</span>
          ),
      }),
      column.display({ id: "internal_status", header: "Review", cell: ({ row }) => <InternalStatusBadge status={row.original.internal_status} /> }),
      column.display({ id: "priority", header: "Priority", cell: ({ row }) => <PriorityLabel priority={row.original.priority} /> }),
      column.display({ id: "evidence", header: "Evidence", cell: ({ row }) => <QualityMeter quality={row.original.evidence_quality} /> }),
      column.display({ id: "site_status", header: "Site", cell: ({ row }) => <SiteStatusBadge status={row.original.site_status} /> }),
      column.display({
        id: "ai_confidence",
        header: "AI",
        cell: ({ row: { original: c } }) => (
          <div className="min-w-0">
            <AIVerdictBadge verdict={c.ai_verdict} confidence={c.ai_confidence} />
            {c.ai_category && <p className="mt-0.5 truncate text-[11px] text-muted-foreground">{c.ai_category}</p>}
          </div>
        ),
      }),
      column.display({
        id: "submission_status",
        header: "Official",
        cell: ({ row }) => <SubmissionStatusBadge status={row.original.submission_status} />,
      }),
      column.display({
        id: "discovery_date",
        header: "Discovered",
        cell: ({ row }) => (
          <span className="tabular text-xs text-muted-foreground">
            {row.original.discovery_date ? formatDay(row.original.discovery_date) : "—"}
          </span>
        ),
      }),
      column.display({
        id: "actions",
        header: () => <span className="sr-only">Actions</span>,
        cell: ({ row: { original: c } }) => (
          <DropdownMenu>
            <DropdownMenuTrigger
              aria-label={`Actions for ${label(c)}`}
              className="grid size-7 place-items-center rounded-md text-muted-foreground hover:bg-accent hover:text-foreground"
            >
              <MoreHorizontal className="size-4" aria-hidden />
            </DropdownMenuTrigger>
            <DropdownMenuContent align="end">
              <DropdownMenuItem onSelect={() => onOpen(c)}>Open</DropdownMenuItem>
              <DropdownMenuItem onSelect={() => onEdit(c)}>Edit</DropdownMenuItem>
              <DropdownMenuSeparator />
              <DropdownMenuItem variant="destructive" onSelect={() => onDelete(c)}>
                Delete
              </DropdownMenuItem>
            </DropdownMenuContent>
          </DropdownMenu>
        ),
      }),
    ],
    [onOpen, onEdit, onDelete],
  );

  const table = useTable({
    features,
    columns,
    data: rows,
    getRowId: (row) => row.id,
    enableRowSelection: true,
    state: { rowSelection: selection },
    onRowSelectionChange: (updater) => onSelectionChange(typeof updater === "function" ? updater(selection) : updater),
  });

  return (
    <div className={cn("overflow-x-auto rounded-xl border bg-card shadow-xs transition-opacity", busy && "opacity-70")}>
      <table aria-label="Candidates" className="w-full min-w-[1180px] text-sm">
        <thead className="sticky top-0 z-10 bg-card">
          {table.getHeaderGroups().map((group) => (
            <tr key={group.id} className="border-b">
              {group.headers.map((header) => {
                const field = header.column.id;
                const sortable = SORTABLE.has(field);
                const active = sort === field;
                return (
                  <th
                    key={header.id}
                    scope="col"
                    aria-sort={active ? (order === "asc" ? "ascending" : "descending") : undefined}
                    className={cn("h-10 px-3 text-left text-xs font-medium whitespace-nowrap text-muted-foreground", field === "select" && "w-10")}
                  >
                    {sortable ? (
                      <button
                        type="button"
                        onClick={() => onSort(field as SortField)}
                        className={cn("inline-flex items-center gap-1 rounded hover:text-foreground", active && "text-foreground")}
                      >
                        <table.FlexRender header={header} />
                        {active ? (
                          order === "asc" ? <ArrowUp className="size-3.5" aria-hidden /> : <ArrowDown className="size-3.5" aria-hidden />
                        ) : (
                          <ArrowUpDown className="size-3.5 opacity-40" aria-hidden />
                        )}
                      </button>
                    ) : (
                      <table.FlexRender header={header} />
                    )}
                  </th>
                );
              })}
            </tr>
          ))}
        </thead>
        <tbody>
          {table.getRowModel().rows.map((row) => (
            <tr
              key={row.id}
              data-state={row.getIsSelected() ? "selected" : undefined}
              className={cn(
                "border-b transition-colors last:border-0 hover:bg-accent/40 data-[state=selected]:bg-accent/70",
                row.original.duplicate.is_duplicate && !row.original.duplicate.is_first && "bg-warning-bg/40",
              )}
            >
              {row.getAllCells().map((cell) => (
                <td key={cell.id} className="px-3 py-2.5 align-middle">
                  <table.FlexRender cell={cell} />
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
