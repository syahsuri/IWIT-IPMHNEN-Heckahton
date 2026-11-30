import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  CircleCheck,
  CircleX,
  Download,
  Info,
  LoaderCircle,
  RefreshCw,
  RotateCcw,
  ShieldCheck,
  TriangleAlert,
  Wrench,
} from "lucide-react";
import { useId, useMemo, useState, type FormEvent, type ReactNode } from "react";
import { Link } from "react-router";

import { Pagination } from "@/components/candidates/Pagination";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { OptionSelect } from "@/components/OptionSelect";
import { PageHeader } from "@/components/PageHeader";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import { useActivity, useDisplayTimeZone, useSystemInfo, useTeam } from "@/hooks/queries";
import { errorMessage } from "@/lib/errors";
import { formatCount, formatDateTime, plural } from "@/lib/format";
import { cn } from "@/lib/utils";
import { api, type ApiError } from "@/services/api";
import type { BackupInfo, ConsistencyIssue, IssueSeverity, RepairAction } from "@/types/api";

const REPAIRS: { code: string; action: RepairAction; label: string }[] = [
  { code: "normalized_url_mismatch", action: "normalized_urls", label: "Recalculate normalized URLs" },
  { code: "submission_status_mismatch", action: "submission_status", label: "Re-sync submission status" },
];

const SEVERITY: Record<IssueSeverity, { label: string; icon: ReactNode; className: string }> = {
  error: { label: "Error", icon: <CircleX className="size-3.5" aria-hidden />, className: "text-destructive" },
  warning: { label: "Warning", icon: <TriangleAlert className="size-3.5" aria-hidden />, className: "text-warning-text" },
  info: { label: "Info", icon: <Info className="size-3.5" aria-hidden />, className: "text-muted-foreground" },
};

export default function SystemPage() {
  return (
    <>
      <PageHeader title="System" description="Data integrity, backups and the audit trail" />
      <div className="grid gap-4 xl:grid-cols-3">
        <DataCheck className="xl:col-span-2" />
        <StorageInfo />
      </div>
      <div className="mt-4 grid gap-4 xl:grid-cols-2">
        <Backups />
        <ActivityLog />
      </div>
    </>
  );
}

function Section({ title, description, actions, className, children }: { title: string; description?: string; actions?: ReactNode; className?: string; children: ReactNode }) {
  const id = useId();
  return (
    <section aria-labelledby={id} className={cn("min-w-0 rounded-xl border bg-card p-5 shadow-xs", className)}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 id={id} className="text-sm font-semibold">
            {title}
          </h2>
          {description && <p className="mt-0.5 text-xs text-muted-foreground">{description}</p>}
        </div>
        {actions}
      </div>
      <div className="mt-4">{children}</div>
    </section>
  );
}

// ------------------------------------------------------------------ data check

function DataCheck({ className }: { className?: string }) {
  const client = useQueryClient();
  const timeZone = useDisplayTimeZone();
  const report = useQuery({ queryKey: ["system", "consistency"], queryFn: api.system.consistency, staleTime: 0 });
  const repair = useMutation<{ changed: Record<string, number> }, ApiError, RepairAction>({
    mutationFn: (action) => api.system.repair([action]),
    onSuccess: () => void client.invalidateQueries(),
  });
  const data = report.data;
  const repairs = REPAIRS.filter((r) => data?.issues.some((i) => i.code === r.code));
  const fixedCount = repair.data ? Object.values(repair.data.changed).reduce((a, b) => a + b, 0) : 0;

  return (
    <Section
      title="Data check"
      description="Reads every CSV file and checks rows, ids, references and derived fields."
      className={className}
      actions={
        <Button variant="outline" size="sm" onClick={() => report.refetch()} disabled={report.isFetching}>
          {report.isFetching ? <LoaderCircle className="animate-spin" aria-hidden /> : <RefreshCw aria-hidden />}
          Run again
        </Button>
      }
    >
      {report.isPending && <Skeleton className="h-24 rounded-lg" />}
      {report.error && <p role="alert" className="text-sm text-destructive">{errorMessage(report.error)}</p>}
      {data && (
        <div className="space-y-4">
          <div
            className={cn(
              "flex flex-wrap items-center gap-x-4 gap-y-1 rounded-lg border px-4 py-3 text-sm",
              data.ok ? "border-outcome-valid/30 bg-outcome-valid/5" : "border-destructive/30 bg-destructive/5",
            )}
          >
            {data.ok ? (
              <p className="flex items-center gap-2 font-medium text-success-text">
                <CircleCheck className="size-4" aria-hidden /> No problems found
              </p>
            ) : (
              <p className="flex items-center gap-2 font-medium text-destructive">
                <CircleX className="size-4" aria-hidden /> Problems need attention
              </p>
            )}
            <p className="text-xs text-muted-foreground">
              {plural(data.counts.error, "error")} · {plural(data.counts.warning, "warning")} · {plural(data.counts.info, "note")} ·
              checked{" "}
              {formatDateTime(data.checked_at, timeZone)}
            </p>
          </div>

          {(repairs.length > 0 || repair.data || repair.error) && (
            <div className="flex flex-wrap items-center gap-2">
              {repairs.map((r) => (
                <Button key={r.action} size="sm" onClick={() => repair.mutate(r.action)} disabled={repair.isPending}>
                  {repair.isPending && repair.variables === r.action ? <LoaderCircle className="animate-spin" aria-hidden /> : <Wrench aria-hidden />}
                  {r.label}
                </Button>
              ))}
              {repair.data && (
                <span className="text-xs text-success-text">
                  Fixed {fixedCount} {fixedCount === 1 ? "record" : "records"}. A backup was taken first.
                </span>
              )}
              {repair.error && <span className="text-xs text-destructive">{errorMessage(repair.error)}</span>}
            </div>
          )}

          {data.issues.length > 0 && <IssuesTable issues={data.issues} />}
          <p className="text-xs text-muted-foreground">
            Errors are rows IWIT cannot use (fix the CSV or restore a backup). Unreadable rows are kept in a “pre-repair”
            backup before a file is rewritten, so nothing is silently lost.
          </p>
        </div>
      )}
    </Section>
  );
}

function IssuesTable({ issues }: { issues: ConsistencyIssue[] }) {
  return (
    <div className="max-h-96 overflow-auto rounded-lg border">
      <table className="w-full text-sm">
        <caption className="sr-only">Data check issues</caption>
        <thead className="sticky top-0 bg-card">
          <tr className="border-b text-left text-xs text-muted-foreground">
            <th scope="col" className="px-3 py-2 font-medium">Severity</th>
            <th scope="col" className="px-3 py-2 font-medium">Table</th>
            <th scope="col" className="px-3 py-2 font-medium">Issue</th>
            <th scope="col" className="px-3 py-2 font-medium">Record</th>
          </tr>
        </thead>
        <tbody>
          {issues.map((issue, index) => {
            const style = SEVERITY[issue.severity];
            return (
              <tr key={index} className="border-b align-top last:border-0">
                <td className={cn("px-3 py-2 whitespace-nowrap", style.className)}>
                  <span className="flex items-center gap-1.5 text-xs font-medium">
                    {style.icon} {style.label}
                  </span>
                </td>
                <td className="px-3 py-2 text-xs whitespace-nowrap">{issue.table}</td>
                <td className="px-3 py-2 text-xs">
                  <p>{issue.message}</p>
                  <p className="font-mono text-[11px] text-muted-foreground">{issue.code}</p>
                </td>
                <td className="px-3 py-2 text-xs whitespace-nowrap">
                  {issue.record_id && issue.table === "candidates" ? (
                    <Link to={`/candidates/${issue.record_id}`} className="font-mono text-primary hover:underline">
                      {issue.record_id}
                    </Link>
                  ) : (
                    issue.record_id && <span className="font-mono">{issue.record_id}</span>
                  )}
                  {issue.line && <span className="ml-1 text-muted-foreground">line {issue.line}</span>}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

// --------------------------------------------------------------------- storage

function StorageInfo() {
  const { data } = useSystemInfo();
  return (
    <Section title="Storage" description="CSV files are the source of truth; there is no database.">
      {!data ? (
        <Skeleton className="h-40 rounded-lg" />
      ) : (
        <div className="space-y-4 text-sm">
          <dl className="grid grid-cols-2 gap-x-6 gap-y-2">
            <div className="col-span-2">
              <dt className="text-xs text-muted-foreground">Data folder</dt>
              <dd className="mt-0.5 font-mono text-xs break-all">{data.data_dir}</dd>
            </div>
            <div>
              <dt className="text-xs text-muted-foreground">Timezone</dt>
              <dd className="mt-0.5">{data.timezone}</dd>
            </div>
            <div>
              <dt className="text-xs text-muted-foreground">Backups kept</dt>
              <dd className="mt-0.5">{data.backup_retention} per table</dd>
            </div>
          </dl>
          <table className="w-full text-sm">
            <caption className="sr-only">Rows per table</caption>
            <tbody className="tabular">
              {Object.entries(data.row_counts).map(([table, count]) => (
                <tr key={table} className="border-b last:border-0">
                  <th scope="row" className="py-1.5 text-left font-mono text-xs font-normal">
                    {table}.csv
                  </th>
                  <td className="py-1.5 text-right">{formatCount(count)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Section>
  );
}

// --------------------------------------------------------------------- backups

interface SnapshotGroup {
  snapshot: string;
  reason: string;
  createdAt: string;
  backups: BackupInfo[];
}

function Backups() {
  const id = useId();
  const client = useQueryClient();
  const timeZone = useDisplayTimeZone();
  const [reason, setReason] = useState("");
  const [table, setTable] = useState("");
  const [shown, setShown] = useState(15);
  const [restoring, setRestoring] = useState<{ kind: "snapshot"; group: SnapshotGroup } | { kind: "table"; backup: BackupInfo } | null>(null);
  const list = useQuery({ queryKey: ["system", "backups"], queryFn: () => api.system.backups() });

  const backupAll = useMutation<BackupInfo[], ApiError, void>({
    mutationFn: () => api.system.backupAll(reason.trim() || "manual"),
    onSuccess: () => {
      setReason("");
      void client.invalidateQueries({ queryKey: ["system"] });
    },
  });
  const restore = useMutation<unknown, ApiError, void>({
    mutationFn: async () => {
      if (!restoring) return;
      return restoring.kind === "snapshot"
        ? api.system.restoreSnapshot(restoring.group.snapshot)
        : api.system.restore(restoring.backup.id);
    },
    onSuccess: () => {
      setRestoring(null);
      void client.invalidateQueries(); // every view may have changed
    },
  });

  const groups = useMemo(() => {
    const map = new Map<string, SnapshotGroup>();
    for (const backup of list.data ?? []) {
      if (table && backup.table !== table) continue;
      const key = `${backup.snapshot}|${backup.reason}`;
      const group = map.get(key) ?? { snapshot: backup.snapshot, reason: backup.reason, createdAt: backup.created_at, backups: [] };
      group.backups.push(backup);
      map.set(key, group);
    }
    return [...map.values()].sort((a, b) => b.snapshot.localeCompare(a.snapshot));
  }, [list.data, table]);
  const tables = [...new Set((list.data ?? []).map((b) => b.table))].sort();

  function submit(event: FormEvent) {
    event.preventDefault();
    backupAll.mutate();
  }

  return (
    <Section
      title="Backups"
      description="Taken automatically before deletes, imports, repairs and restores. Restoring always backs up the current file first."
    >
      <form onSubmit={submit} className="flex flex-wrap items-end gap-2">
        <div className="grid gap-1.5">
          <Label htmlFor={id} className="text-xs">
            Reason
          </Label>
          <Input id={id} value={reason} onChange={(e) => setReason(e.target.value)} placeholder="manual" maxLength={40} className="h-8 w-48 bg-card" />
        </div>
        <Button type="submit" size="sm" disabled={backupAll.isPending}>
          {backupAll.isPending ? <LoaderCircle className="animate-spin" aria-hidden /> : <ShieldCheck aria-hidden />}
          Back up all tables
        </Button>
        <OptionSelect
          ariaLabel="Filter backups by table"
          size="sm"
          className="ml-auto w-44"
          value={table}
          onValueChange={setTable}
          options={[{ value: "", label: "All tables" }, ...tables.map((t) => ({ value: t, label: t }))]}
        />
      </form>
      {backupAll.error && <p className="mt-2 text-xs text-destructive">{errorMessage(backupAll.error)}</p>}

      {list.isPending ? (
        <Skeleton className="mt-4 h-32 rounded-lg" />
      ) : groups.length === 0 ? (
        <p className="mt-6 text-center text-sm text-muted-foreground">No backups yet.</p>
      ) : (
        <ul className="mt-4 space-y-2">
          {groups.slice(0, shown).map((group) => (
            <li
              key={`${group.snapshot}|${group.reason}`}
              aria-label={`${group.reason} ${formatDateTime(group.createdAt, timeZone)}`}
              className="rounded-lg border p-3"
            >
              <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
                <span className="tabular text-sm font-medium">{formatDateTime(group.createdAt, timeZone)}</span>
                <span className="rounded bg-accent px-1.5 py-px font-mono text-[11px]">{group.reason}</span>
                <span className="text-xs text-muted-foreground">
                  {group.backups.length} {group.backups.length === 1 ? "table" : "tables"}
                </span>
                {group.backups.length > 1 && (
                  <Button variant="outline" size="xs" className="ml-auto" onClick={() => setRestoring({ kind: "snapshot", group })}>
                    <RotateCcw aria-hidden /> Restore all
                  </Button>
                )}
              </div>
              <ul className="mt-2 divide-y text-xs">
                {group.backups.map((backup) => (
                  <li key={backup.id} className="flex items-center gap-3 py-1.5">
                    <span className="font-mono">{backup.table}</span>
                    <span className="text-muted-foreground">{formatCount(Math.ceil(backup.size / 1024))} KB</span>
                    <span className="ml-auto flex gap-1">
                      <Button asChild variant="ghost" size="xs">
                        <a href={api.system.backupUrl(backup.id)} download aria-label={`Download ${backup.table} backup`}>
                          <Download aria-hidden />
                        </a>
                      </Button>
                      <Button variant="ghost" size="xs" aria-label={`Restore ${backup.table}`} onClick={() => setRestoring({ kind: "table", backup })}>
                        <RotateCcw aria-hidden /> Restore
                      </Button>
                    </span>
                  </li>
                ))}
              </ul>
            </li>
          ))}
        </ul>
      )}
      {groups.length > shown && (
        <Button variant="ghost" size="sm" className="mt-2 w-full" onClick={() => setShown(shown + 15)}>
          Show older backups ({groups.length - shown} more)
        </Button>
      )}

      <ConfirmDialog
        open={restoring !== null}
        onOpenChange={(open) => !open && setRestoring(null)}
        title={restoring?.kind === "snapshot" ? "Restore this snapshot?" : `Restore ${restoring?.kind === "table" ? restoring.backup.table : ""}?`}
        description={
          restoring?.kind === "snapshot"
            ? `These tables will be replaced with their state from ${formatDateTime(restoring.group.createdAt, timeZone)}: ${restoring.group.backups
                .map((b) => b.table)
                .filter((t) => t !== "activity_logs")
                .join(", ")}. The activity log is kept, so the history of what happened stays intact. Each current file is backed up first (reason “pre-restore”), so this can be undone.`
            : "The table will be replaced with this backup. The current file is backed up first (reason “pre-restore”), so this can be undone. Restoring one table alone can leave references to other tables out of step — run the data check afterwards."
        }
        confirmLabel={restoring?.kind === "snapshot" ? "Restore snapshot" : "Restore table"}
        pending={restore.isPending}
        error={restore.error ? errorMessage(restore.error) : null}
        onConfirm={() => restore.mutate()}
      />
    </Section>
  );
}

// -------------------------------------------------------------------- activity

const ENTITY_TYPES = ["candidate", "submission", "evidence", "team_member", "research_source", "system"];

function ActivityLog() {
  const timeZone = useDisplayTimeZone();
  const { data: team = [] } = useTeam();
  const [actor, setActor] = useState("");
  const [entityType, setEntityType] = useState("");
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(50);
  const params = useMemo(() => {
    const p = new URLSearchParams({ page: String(page), page_size: String(pageSize) });
    if (actor) p.set("actor", actor);
    if (entityType) p.set("entity_type", entityType);
    return p;
  }, [actor, entityType, page, pageSize]);
  const { data, isPending } = useActivity(params);

  return (
    <Section title="Activity log" description="Every change, who made it (from “Acting as”) and when.">
      <div className="flex flex-wrap gap-2">
        <OptionSelect
          ariaLabel="Filter by person"
          size="sm"
          className="w-40"
          value={actor}
          onValueChange={(v) => {
            setActor(v);
            setPage(1);
          }}
          options={[{ value: "", label: "Everyone" }, ...team.map((m) => ({ value: m.name, label: m.name }))]}
        />
        <OptionSelect
          ariaLabel="Filter by type"
          size="sm"
          className="w-44"
          value={entityType}
          onValueChange={(v) => {
            setEntityType(v);
            setPage(1);
          }}
          options={[{ value: "", label: "All record types" }, ...ENTITY_TYPES.map((t) => ({ value: t, label: t.replace("_", " ") }))]}
        />
      </div>
      {isPending ? (
        <Skeleton className="mt-4 h-48 rounded-lg" />
      ) : !data || data.items.length === 0 ? (
        <p className="mt-6 text-center text-sm text-muted-foreground">No activity recorded.</p>
      ) : (
        <>
          <div className="mt-4 max-h-[28rem] overflow-auto rounded-lg border">
            <table className="w-full text-sm">
              <caption className="sr-only">Activity log entries</caption>
              <thead className="sticky top-0 bg-card">
                <tr className="border-b text-left text-xs text-muted-foreground">
                  <th scope="col" className="px-3 py-2 font-medium">When</th>
                  <th scope="col" className="px-3 py-2 font-medium">Who</th>
                  <th scope="col" className="px-3 py-2 font-medium">Action</th>
                </tr>
              </thead>
              <tbody>
                {data.items.map((entry) => (
                  <tr key={entry.id} className="border-b align-top last:border-0">
                    <td className="tabular px-3 py-2 text-xs whitespace-nowrap text-muted-foreground">{formatDateTime(entry.timestamp, timeZone)}</td>
                    <td className="px-3 py-2 text-xs whitespace-nowrap">{entry.actor || <span className="text-muted-foreground">—</span>}</td>
                    <td className="px-3 py-2 text-xs">
                      <p>
                        <span className="font-medium">{entry.action}</span>
                        {entry.entity_id && (
                          <>
                            {" · "}
                            {entry.entity_type === "candidate" && entry.entity_id.startsWith("CAN-") ? (
                              <Link to={`/candidates/${entry.entity_id}`} className="font-mono text-primary hover:underline">
                                {entry.entity_id}
                              </Link>
                            ) : (
                              <span className="font-mono">{entry.entity_id}</span>
                            )}
                          </>
                        )}
                      </p>
                      {entry.details && <p className="mt-0.5 break-words text-muted-foreground">{entry.details}</p>}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="mt-3">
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
          </div>
        </>
      )}
    </Section>
  );
}
