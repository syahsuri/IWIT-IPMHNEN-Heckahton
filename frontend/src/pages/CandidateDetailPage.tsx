import { useMutation } from "@tanstack/react-query";
import { ArrowLeft, Briefcase, Check, Copy, Pencil, ShieldAlert, Trash2, TriangleAlert } from "lucide-react";
import { useId, useMemo, useState, type ReactNode } from "react";
import { Link, useNavigate, useParams } from "react-router";

import { CandidateFormDialog } from "@/components/candidates/CandidateFormDialog";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { EvidenceList, SourceLink } from "@/components/evidence/EvidenceList";
import { IntelCard } from "@/components/intel/IntelCard";
import { OptionSelect } from "@/components/OptionSelect";
import {
  DuplicateMarker,
  InternalStatusBadge,
  PriorityLabel,
  QualityMeter,
  SubmissionStatusBadge,
} from "@/components/StatusBadges";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { useActivity, useCandidate, useDisplayTimeZone, useInvalidateResearchData } from "@/hooks/queries";
import { usePageTitle } from "@/hooks/usePageTitle";
import { INTERNAL_STATUSES } from "@/lib/candidates";
import { errorMessage } from "@/lib/errors";
import { formatDateTime, formatDay } from "@/lib/format";
import { api, ApiError } from "@/services/api";
import type { Candidate, CandidateDetail, Case, InternalStatus } from "@/types/api";

export default function CandidateDetailPage() {
  const { candidateId = "" } = useParams();
  const { data, isPending, error } = useCandidate(candidateId);

  if (isPending) {
    return (
      <div className="space-y-4" aria-busy="true">
        <Skeleton className="h-16 rounded-xl" />
        <Skeleton className="h-80 rounded-xl" />
      </div>
    );
  }
  if (error || !data) {
    const missing = error instanceof ApiError && error.status === 404;
    return (
      <div className="grid min-h-[40vh] place-items-center text-center">
        <div>
          <h1 className="text-xl font-semibold">{missing ? "Candidate not found" : "Candidate could not be loaded"}</h1>
          <p className="mt-1 text-sm text-muted-foreground">{missing ? `No record with id ${candidateId}.` : errorMessage(error)}</p>
          <Button asChild variant="outline" size="sm" className="mt-4">
            <Link to="/candidates">Back to candidates</Link>
          </Button>
        </div>
      </div>
    );
  }
  return <CandidateView candidate={data} />;
}

function CandidateView({ candidate }: { candidate: CandidateDetail }) {
  usePageTitle(candidate.normalized_url);
  const navigate = useNavigate();
  const timeZone = useDisplayTimeZone();
  const invalidate = useInvalidateResearchData();
  const [editOpen, setEditOpen] = useState(false);
  const [deleteOpen, setDeleteOpen] = useState(false);

  const startCase = useMutation<Case, ApiError, void>({
    mutationFn: () => api.cases.fromCandidate(candidate.id),
    onSuccess: (created) => navigate(`/cases/${created.id}`),
  });

  const remove = useMutation<void, ApiError, void>({
    mutationFn: () => api.candidates.remove(candidate.id),
    onSuccess: () => {
      invalidate();
      navigate("/candidates");
    },
  });

  return (
    <>
      <Link to="/candidates" className="mb-3 inline-flex items-center gap-1 text-xs text-muted-foreground hover:text-foreground">
        <ArrowLeft className="size-3.5" aria-hidden /> Candidates
      </Link>

      <div className="mb-6 flex flex-wrap items-start justify-between gap-4">
        <div className="min-w-0">
          <h1 className="font-mono text-xl font-semibold tracking-tight break-all sm:text-2xl">{candidate.normalized_url}</h1>
          <div className="mt-2 flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
            <span className="tabular">{candidate.id}</span>
            <span aria-hidden>·</span>
            <span>{candidate.domain}</span>
            <InternalStatusBadge status={candidate.internal_status} />
            <SubmissionStatusBadge status={candidate.submission_status} />
            <PriorityLabel priority={candidate.priority} />
            {candidate.duplicate.is_duplicate && (
              <DuplicateMarker isFirst={candidate.duplicate.is_first} firstId={candidate.duplicate.first_record_id} />
            )}
          </div>
        </div>
        <div className="flex flex-wrap justify-end gap-2">
          <Button size="sm" onClick={() => startCase.mutate()} disabled={startCase.isPending}>
            <Briefcase aria-hidden /> Create case
          </Button>
          <Button variant="outline" size="sm" onClick={() => setEditOpen(true)}>
            <Pencil aria-hidden /> Edit
          </Button>
          <Button
            variant="outline"
            size="sm"
            onClick={() => {
              remove.reset();
              setDeleteOpen(true);
            }}
          >
            <Trash2 aria-hidden /> Delete
          </Button>
        </div>
      </div>

      {startCase.error && (
        <p role="alert" className="mb-4 text-sm text-destructive">
          {errorMessage(startCase.error)}
        </p>
      )}

      {candidate.duplicate_records.length > 0 && (
        <div className="mb-4 flex items-start gap-2 rounded-lg border border-warning-border bg-warning-bg px-4 py-3 text-sm text-warning-text">
          <TriangleAlert className="mt-0.5 size-4 shrink-0" aria-hidden />
          <div>
            <p>
              This normalized URL is recorded {candidate.duplicate.group_size} times internally.{" "}
              {candidate.duplicate.is_first
                ? "This is the earliest record."
                : `The earliest record is ${candidate.duplicate.first_record_id}.`}
            </p>
            <p className="mt-1">
              Also recorded as{" "}
              {candidate.duplicate_records.map((d, i) => (
                <span key={d.id}>
                  {i > 0 && ", "}
                  <Link to={`/candidates/${d.id}`} className="font-mono font-medium underline underline-offset-2">
                    {d.id}
                  </Link>{" "}
                  ({d.researcher || "unassigned"}, {formatDay(d.created_at.slice(0, 10))})
                </span>
              ))}
            </p>
          </div>
        </div>
      )}

      <div className="grid gap-4 lg:grid-cols-3">
        <div className="space-y-4 lg:col-span-2">
          <InvestigationCard candidate={candidate} timeZone={timeZone} />
          <AssessmentCard candidate={candidate} />
          <IntelCard candidate={candidate} timeZone={timeZone} />
          <EvidenceList candidateId={candidate.id} items={candidate.evidence} />
        </div>
        <div className="space-y-4">
          <OfficialStatusCard candidate={candidate} timeZone={timeZone} />
          <ActivityCard candidateId={candidate.id} timeZone={timeZone} />
        </div>
      </div>

      <CandidateFormDialog
        open={editOpen}
        onOpenChange={setEditOpen}
        candidate={candidate}
        hasEvidenceRecords={candidate.evidence.length > 0}
      />
      <ConfirmDialog
        open={deleteOpen}
        onOpenChange={setDeleteOpen}
        title="Delete this candidate?"
        description={`${candidate.normalized_url} and its ${candidate.evidence.length} evidence record(s) will be removed. A backup of the data files is kept.`}
        confirmLabel="Delete candidate"
        pending={remove.isPending}
        error={remove.error ? errorMessage(remove.error) : null}
        onConfirm={() => remove.mutate()}
      />
    </>
  );
}

function Card({ title, description, children }: { title: string; description?: string; children: ReactNode }) {
  const id = useId();
  return (
    <section aria-labelledby={id} className="min-w-0 rounded-xl border bg-card p-5 shadow-xs">
      <h2 id={id} className="text-sm font-semibold">
        {title}
      </h2>
      {description && <p className="mt-0.5 text-xs text-muted-foreground">{description}</p>}
      <div className="mt-4">{children}</div>
    </section>
  );
}

function Facts({ rows }: { rows: [string, ReactNode][] }) {
  return (
    <dl className="grid gap-x-6 gap-y-3 sm:grid-cols-2">
      {rows.map(([label, value]) => (
        <div key={label} className="min-w-0">
          <dt className="text-xs text-muted-foreground">{label}</dt>
          <dd className="mt-0.5 text-sm break-words">{value || <span className="text-muted-foreground">—</span>}</dd>
        </div>
      ))}
    </dl>
  );
}

function InvestigationCard({ candidate, timeZone }: { candidate: Candidate; timeZone?: string }) {
  return (
    <Card title="Investigation">
      <div className="mb-4">
        <p className="flex items-center gap-1.5 text-xs text-muted-foreground">
          <ShieldAlert className="size-3.5" aria-hidden />
          Original URL as found — shown as text so it is not opened by accident
        </p>
        <div className="mt-1 flex items-start gap-2">
          <code className="flex-1 rounded-md bg-muted px-2.5 py-1.5 font-mono text-[13px] break-all">{candidate.original_url}</code>
          <CopyButton text={candidate.original_url} label="Copy original URL" />
        </div>
      </div>
      <Facts
        rows={[
          ["Category", candidate.category],
          ["Researcher", candidate.researcher || "Unassigned"],
          ["Discovery source", candidate.discovery_source],
          ["Discovery date", candidate.discovery_date ? formatDay(candidate.discovery_date) + ` ${candidate.discovery_date.slice(0, 4)}` : ""],
          ["Added", formatDateTime(candidate.created_at, timeZone)],
          ["Last updated", formatDateTime(candidate.updated_at, timeZone)],
        ]}
      />
    </Card>
  );
}

function AssessmentCard({ candidate }: { candidate: Candidate }) {
  const id = useId();
  const invalidate = useInvalidateResearchData();
  const setStatus = useMutation<Candidate, ApiError, InternalStatus>({
    mutationFn: (internal_status) => api.candidates.update(candidate.id, { internal_status }),
    onSuccess: invalidate,
  });
  return (
    <Card title="Assessment" description="The team's internal judgement against the organizer's criteria — not an official decision.">
      <div className="mb-4 grid gap-1.5 sm:max-w-xs">
        <label htmlFor={id} className="text-xs font-medium">
          Review status
        </label>
        <OptionSelect
          id={id}
          ariaLabel="Review status"
          value={candidate.internal_status}
          onValueChange={(v) => setStatus.mutate(v as InternalStatus)}
          options={INTERNAL_STATUSES.map((s) => ({ value: s, label: s }))}
          disabled={setStatus.isPending}
        />
        {setStatus.isError && <p className="text-xs text-destructive">{errorMessage(setStatus.error)}</p>}
      </div>
      <Facts
        rows={[
          ["Evidence quality", <QualityMeter key="q" quality={candidate.evidence_quality} />],
          ["Evidence URL", candidate.evidence_url ? <SourceLink key="u" url={candidate.evidence_url} /> : ""],
          ["Evidence notes", candidate.evidence_notes && <span className="whitespace-pre-line">{candidate.evidence_notes}</span>],
          ["Reviewer notes", candidate.reviewer_notes && <span className="whitespace-pre-line">{candidate.reviewer_notes}</span>],
        ]}
      />
    </Card>
  );
}

function OfficialStatusCard({ candidate, timeZone }: { candidate: CandidateDetail; timeZone?: string }) {
  return (
    <Card title="Official status" description="Recorded from the competition platform on the Submissions page.">
      <div className="space-y-3 text-sm">
        <SubmissionStatusBadge status={candidate.submission_status} />
        {candidate.submission_timestamp && (
          <p className="text-xs text-muted-foreground">
            Submitted <span className="tabular text-foreground">{formatDateTime(candidate.submission_timestamp, timeZone)}</span>
          </p>
        )}
        {candidate.official_rejection_reason && (
          <p className="text-xs">
            <span className="text-muted-foreground">Rejection reason: </span>
            {candidate.official_rejection_reason}
          </p>
        )}
        {candidate.submissions.length > 0 ? (
          <ul className="divide-y rounded-md border text-xs">
            {candidate.submissions.map((s) => (
              <li key={s.id} className="flex flex-wrap items-center justify-between gap-2 px-3 py-2">
                <span className="font-mono">{s.id}</span>
                <span className="tabular text-muted-foreground">{formatDateTime(s.submitted_at, timeZone)}</span>
                <SubmissionStatusBadge status={s.official_status} />
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-xs text-muted-foreground">No submission recorded for this candidate.</p>
        )}
      </div>
    </Card>
  );
}

function ActivityCard({ candidateId, timeZone }: { candidateId: string; timeZone?: string }) {
  const params = useMemo(() => new URLSearchParams({ entity_id: candidateId, page_size: "20" }), [candidateId]);
  const { data } = useActivity(params);
  return (
    <Card title="Activity">
      {!data || data.items.length === 0 ? (
        <p className="text-xs text-muted-foreground">No recorded activity.</p>
      ) : (
        <ol className="space-y-2.5">
          {data.items.map((entry) => (
            <li key={entry.id} className="text-xs">
              <p>
                <span className="font-medium">{entry.action}</span>
                {entry.actor && <span className="text-muted-foreground"> · {entry.actor}</span>}
              </p>
              <p className="tabular text-muted-foreground">{formatDateTime(entry.timestamp, timeZone)}</p>
              {entry.details && <p className="mt-0.5 break-words text-muted-foreground">{entry.details}</p>}
            </li>
          ))}
        </ol>
      )}
    </Card>
  );
}

function CopyButton({ text, label }: { text: string; label: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <Button
      variant="ghost"
      size="icon-sm"
      aria-label={label}
      onClick={async () => {
        try {
          await navigator.clipboard.writeText(text);
          setCopied(true);
          setTimeout(() => setCopied(false), 1500);
        } catch {
          /* clipboard unavailable (insecure context) */
        }
      }}
    >
      {copied ? <Check aria-hidden /> : <Copy aria-hidden />}
    </Button>
  );
}
