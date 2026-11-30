import { CircleX, LoaderCircle, RefreshCw, Sparkles, TriangleAlert } from "lucide-react";
import { Link } from "react-router";

import { HeroPoints } from "@/components/dashboard/HeroPoints";
import { HorizontalBars } from "@/components/dashboard/HorizontalBars";
import { OfficialResults } from "@/components/dashboard/OfficialResults";
import { PipelineStats } from "@/components/dashboard/PipelineStats";
import { PointsProgress } from "@/components/dashboard/PointsProgress";
import { SubmissionTimeline } from "@/components/dashboard/SubmissionTimeline";
import { TeamPerformance } from "@/components/dashboard/TeamPerformance";
import { PageHeader } from "@/components/PageHeader";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { useDashboard, useDisplayTimeZone } from "@/hooks/queries";
import { isEmptyDashboard, pipelineRows, topCategories } from "@/lib/dashboard";
import { formatTime } from "@/lib/format";
import { cn } from "@/lib/utils";

export default function DashboardPage() {
  const { data, error, isPending, isFetching, refetch, dataUpdatedAt } = useDashboard();
  const timeZone = useDisplayTimeZone();

  const actions = (
    <>
      {data && (
        <span className="text-xs text-muted-foreground">Updated {formatTime(new Date(dataUpdatedAt).toISOString(), timeZone)}</span>
      )}
      <Button variant="outline" size="sm" onClick={() => refetch()} disabled={isFetching} aria-label="Refresh dashboard">
        {isFetching ? <LoaderCircle className="animate-spin" aria-hidden /> : <RefreshCw aria-hidden />}
        Refresh
      </Button>
    </>
  );

  return (
    <>
      <PageHeader title="Dashboard" description="Research pipeline and official competition results" actions={actions} />

      {isPending && <DashboardSkeleton />}

      {error && !data && (
        <div role="alert" className="flex items-start gap-3 rounded-xl border bg-card p-5">
          <CircleX className="mt-0.5 size-5 shrink-0 text-destructive" aria-hidden />
          <div className="flex-1">
            <p className="font-medium">Dashboard could not be loaded</p>
            <p className="mt-0.5 text-sm text-muted-foreground">{error.message}</p>
          </div>
          <Button variant="outline" size="sm" onClick={() => refetch()}>
            Retry
          </Button>
        </div>
      )}

      {data && (
        <div className={cn("space-y-6 transition-opacity", isFetching && "opacity-90")}>
          {isEmptyDashboard(data) && <WelcomeCallout />}

          {data.candidates.invalid_rows > 0 && (
            <p
              role="status"
              className="flex items-start gap-2 rounded-lg border border-warning-border bg-warning-bg px-4 py-3 text-sm text-warning-text"
            >
              <TriangleAlert className="mt-0.5 size-4 shrink-0" aria-hidden />
              <span>
                {data.candidates.invalid_rows} rows could not be read and are excluded from these numbers.{" "}
                <Link to="/system" className="font-medium underline underline-offset-4">
                  Run the data check
                </Link>
              </span>
            </p>
          )}

          <div className="grid gap-4 lg:grid-cols-3">
            <HeroPoints official={data.official} timeZone={timeZone} />
            <OfficialResults official={data.official} className="lg:col-span-2" />
          </div>

          <PipelineStats counts={data.candidates} />

          <div className="grid gap-4 lg:grid-cols-3">
            <SubmissionTimeline timeline={data.timeline} className="lg:col-span-2" />
            <PointsProgress timeline={data.timeline} />
          </div>

          <div className="grid gap-4 lg:grid-cols-2">
            <HorizontalBars
              title="Category distribution"
              description="Candidates per research category"
              rows={topCategories(data.by_category).map((r) => ({ label: r.category, value: r.count }))}
              valueLabel="Candidates"
              emptyText="No candidates yet."
            />
            <HorizontalBars
              title="Internal review stages"
              description="Candidates by the team's own review status"
              rows={pipelineRows(data.by_internal_status).map((r) => ({ label: r.status, value: r.count }))}
              valueLabel="Candidates"
              emptyText="No candidates yet."
            />
          </div>

          <TeamPerformance rows={data.team_performance} />
        </div>
      )}
    </>
  );
}

function WelcomeCallout() {
  return (
    <div className="flex flex-col gap-4 rounded-xl border bg-card p-5 sm:flex-row sm:items-center">
      <span className="grid size-10 shrink-0 place-items-center rounded-lg bg-primary/10 text-primary">
        <Sparkles className="size-5" aria-hidden />
      </span>
      <div className="flex-1">
        <p className="font-medium">No research recorded yet</p>
        <p className="mt-0.5 text-sm text-muted-foreground">
          Register up to four team members, then start logging candidate websites with documented evidence.
        </p>
      </div>
      <div className="flex gap-2">
        <Button asChild variant="outline" size="sm">
          <Link to="/team">Add team members</Link>
        </Button>
        <Button asChild size="sm">
          <Link to="/candidates">Add candidates</Link>
        </Button>
      </div>
    </div>
  );
}

function DashboardSkeleton() {
  return (
    <div className="space-y-6" aria-busy="true" aria-label="Loading dashboard">
      <div className="grid gap-4 lg:grid-cols-3">
        <Skeleton className="h-64 rounded-xl" />
        <Skeleton className="h-64 rounded-xl lg:col-span-2" />
      </div>
      <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-5">
        {Array.from({ length: 5 }, (_, i) => (
          <Skeleton key={i} className="h-24 rounded-lg" />
        ))}
      </div>
      <Skeleton className="h-72 rounded-xl" />
    </div>
  );
}
