import { useQuery } from "@tanstack/react-query";
import { Download, FileSpreadsheet, FileText, Info, Upload } from "lucide-react";
import { useId, useState } from "react";
import { Link } from "react-router";

import { PageHeader } from "@/components/PageHeader";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { useDisplayTimeZone } from "@/hooks/queries";
import { errorMessage } from "@/lib/errors";
import { api } from "@/services/api";
import type { ReportInfo } from "@/types/api";

const FORMAT_LABEL = { xlsx: "Excel", csv: "CSV" } as const;

export default function ReportsPage() {
  const { data, isPending, error } = useQuery({ queryKey: ["reports"], queryFn: api.reports.list, staleTime: Infinity });
  const timeZone = useDisplayTimeZone();
  const groups = new Map<string, ReportInfo[]>();
  for (const report of data ?? []) groups.set(report.group, [...(groups.get(report.group) ?? []), report]);

  return (
    <>
      <PageHeader
        title="Reports"
        description="Downloadable CSV and Excel reports, generated from the current data"
        actions={
          <Button asChild variant="outline">
            <Link to="/candidates/import">
              <Upload aria-hidden /> Import candidates
            </Link>
          </Button>
        }
      />

      <p className="mb-6 flex items-start gap-2 rounded-lg border bg-card px-4 py-3 text-sm text-muted-foreground">
        <Info className="mt-0.5 size-4 shrink-0 text-primary" aria-hidden />
        <span>
          Times are shown in {timeZone ?? "the server's timezone"}, to the second. Excel files have formatted headers and
          filters; text that looks like a spreadsheet formula is stored as plain text (CSV cells get a leading apostrophe) so
          nothing is executed when a file is opened. The CSV data files remain the source of truth.
        </span>
      </p>

      <WriteupCard />

      {isPending && <Skeleton className="h-64 rounded-xl" />}
      {error && <p role="alert" className="text-sm text-destructive">{errorMessage(error)}</p>}

      <div className="grid gap-4 lg:grid-cols-3">
        {[...groups.entries()].map(([group, reports]) => (
          <ReportGroup key={group} title={group} reports={reports} />
        ))}
      </div>
    </>
  );
}

function ReportGroup({ title, reports }: { title: string; reports: ReportInfo[] }) {
  const id = useId();
  return (
    <section aria-labelledby={id} className="rounded-xl border bg-card p-5 shadow-xs">
      <h2 id={id} className="text-sm font-semibold">
        {title}
      </h2>
      <ul className="mt-3 divide-y">
        {reports.map((report) => (
          <li key={report.key} aria-label={report.title} className="py-3">
            <div className="flex items-start gap-2.5">
              <FileSpreadsheet className="mt-0.5 size-4 shrink-0 text-muted-foreground" aria-hidden />
              <div className="min-w-0 flex-1">
                <p className="text-sm font-medium">{report.title}</p>
                <p className="text-xs text-muted-foreground">{report.description}</p>
                <div className="mt-2 flex flex-wrap gap-2">
                  {(["xlsx", "csv"] as const)
                    .filter((format) => report.formats.includes(format))
                    .map((format) => (
                      <Button key={format} asChild variant={format === "xlsx" ? "default" : "outline"} size="xs">
                        <a href={api.reports.url(report.key, format)} download aria-label={`Download ${report.title} as ${FORMAT_LABEL[format]}`}>
                          <Download aria-hidden /> {FORMAT_LABEL[format]}
                        </a>
                      </Button>
                    ))}
                </div>
              </div>
            </div>
          </li>
        ))}
      </ul>
    </section>
  );
}

/** Markdown draft of the write-up the top three teams must hand in. */
function WriteupCard() {
  const id = useId();
  const [team, setTeam] = useState("");
  return (
    <section aria-labelledby={`${id}-h`} className="mb-4 rounded-xl border bg-card p-5 shadow-xs">
      <div className="flex flex-wrap items-end gap-4">
        <div className="min-w-0 flex-1 basis-80">
          <h2 id={`${id}-h`} className="flex items-center gap-2 text-sm font-semibold">
            <FileText className="size-4 text-muted-foreground" aria-hidden /> Competition write-up (draft)
          </h2>
          <p className="mt-0.5 text-xs text-muted-foreground">
            Markdown in Indonesian: results, team, methodology, sources, statistics, daily timeline, rejection reasons and
            compliance, built from the current data. Sections marked “Lengkapi oleh tim” are for the team's own narrative.
          </p>
        </div>
        <div className="grid gap-1">
          <label htmlFor={`${id}-team`} className="text-xs font-medium">
            Team name
          </label>
          <Input id={`${id}-team`} value={team} onChange={(e) => setTeam(e.target.value)} className="h-8 w-56" placeholder="e.g. Developer Dadakan" />
        </div>
        <Button asChild size="sm">
          <a href={api.reports.writeupUrl(team)} download aria-label="Download write-up draft as Markdown">
            <Download aria-hidden /> Markdown
          </a>
        </Button>
      </div>
    </section>
  );
}
