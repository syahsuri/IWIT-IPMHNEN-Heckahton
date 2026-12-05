import { useMutation } from "@tanstack/react-query";
import { ArrowLeft, Trash2 } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router";

import { CaseAbuse } from "@/components/cases/CaseAbuse";
import { CaseClaims } from "@/components/cases/CaseClaims";
import { CaseDossier } from "@/components/cases/CaseDossier";
import { CaseEffects } from "@/components/cases/CaseEffects";
import { CaseMembers } from "@/components/cases/CaseMembers";
import { CaseOverview } from "@/components/cases/CaseOverview";
import { CaseScreenshots } from "@/components/cases/CaseScreenshots";
import { CaseSubmissionLog } from "@/components/cases/CaseSubmissionLog";
import { CaseStatusBadge } from "@/components/cases/shared";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useCase, useInvalidateCases } from "@/hooks/queries";
import { usePageTitle } from "@/hooks/usePageTitle";
import { categoryLabel } from "@/lib/cases";
import { errorMessage } from "@/lib/errors";
import { api, ApiError } from "@/services/api";
import type { Case } from "@/types/api";

const TABS = [
  { value: "overview", label: "Overview" },
  { value: "members", label: "Cluster" },
  { value: "claims", label: "Claims" },
  { value: "screenshots", label: "Screenshots" },
  { value: "abuse", label: "Abuse reports" },
  { value: "dossier", label: "Dossier & checks" },
  { value: "log", label: "Submission log" },
  { value: "effects", label: "Effect" },
] as const;

export default function CaseDetailPage() {
  const { caseId = "" } = useParams();
  const { data, isPending, error } = useCase(caseId);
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
          <h1 className="text-xl font-semibold">{missing ? "Case not found" : "Case could not be loaded"}</h1>
          <p className="mt-1 text-sm text-muted-foreground">{missing ? `No case with id ${caseId}.` : errorMessage(error)}</p>
          <Button asChild variant="outline" size="sm" className="mt-4">
            <Link to="/cases">Back to cases</Link>
          </Button>
        </div>
      </div>
    );
  }
  return <CaseView caseData={data} />;
}

function CaseView({ caseData }: { caseData: Case }) {
  usePageTitle(`${caseData.id} ${caseData.seed_domain}`);
  const navigate = useNavigate();
  const invalidate = useInvalidateCases();
  const [params, setParams] = useSearchParams();
  const [deleteOpen, setDeleteOpen] = useState(false);
  const tab = TABS.some((t) => t.value === params.get("tab")) ? (params.get("tab") as string) : "overview";
  const remove = useMutation<void, ApiError, void>({
    mutationFn: () => api.cases.remove(caseData.id),
    onSuccess: () => {
      invalidate();
      navigate("/cases");
    },
  });
  const submitted = caseData.status === "submitted" || caseData.status === "updated";

  return (
    <>
      <Link to="/cases" className="mb-3 inline-flex items-center gap-1 text-xs text-muted-foreground hover:text-foreground">
        <ArrowLeft className="size-3.5" aria-hidden /> Cases
      </Link>
      <div className="mb-5 flex flex-wrap items-start justify-between gap-4">
        <div className="min-w-0">
          <h1 className="font-mono text-xl font-semibold tracking-tight break-all sm:text-2xl">{caseData.seed_domain}</h1>
          <div className="mt-2 flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
            <span className="tabular">{caseData.id}</span>
            <span aria-hidden>·</span>
            <span>{categoryLabel(caseData.category_claim)}</span>
            <CaseStatusBadge status={caseData.status} />
            <span>
              v{caseData.version} · {caseData.members.length} domain(s) · {caseData.claims.length} claim(s)
            </span>
          </div>
        </div>
        {!submitted && (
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
        )}
      </div>

      <Tabs value={tab} onValueChange={(value) => setParams(value === "overview" ? {} : { tab: value }, { replace: true })}>
        <TabsList className="mb-4 h-auto max-w-full flex-wrap justify-start">
          {TABS.map((t) => (
            <TabsTrigger key={t.value} value={t.value}>
              {t.label}
            </TabsTrigger>
          ))}
        </TabsList>
        <TabsContent value="overview">
          <CaseOverview caseData={caseData} />
        </TabsContent>
        <TabsContent value="members">
          <CaseMembers caseData={caseData} />
        </TabsContent>
        <TabsContent value="claims">
          <CaseClaims caseData={caseData} />
        </TabsContent>
        <TabsContent value="screenshots">
          <CaseScreenshots caseData={caseData} />
        </TabsContent>
        <TabsContent value="abuse">
          <CaseAbuse caseData={caseData} />
        </TabsContent>
        <TabsContent value="dossier">
          <CaseDossier caseData={caseData} />
        </TabsContent>
        <TabsContent value="log">
          <CaseSubmissionLog caseData={caseData} />
        </TabsContent>
        <TabsContent value="effects">
          <CaseEffects caseData={caseData} />
        </TabsContent>
      </Tabs>

      <ConfirmDialog
        open={deleteOpen}
        onOpenChange={setDeleteOpen}
        title="Delete this case?"
        description={`${caseData.id} (${caseData.seed_domain}) will be removed from the list. Its last version, screenshot files and archived dossiers stay on disk.`}
        confirmLabel="Delete case"
        pending={remove.isPending}
        error={remove.error ? errorMessage(remove.error) : null}
        onConfirm={() => remove.mutate()}
      />
    </>
  );
}
