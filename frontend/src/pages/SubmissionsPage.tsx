import { Info, ListChecks, ListPlus, Plus } from "lucide-react";
import { useMemo, useState } from "react";
import { useSearchParams } from "react-router";

import { PageHeader } from "@/components/PageHeader";
import { BulkRecordDialog, BulkStatusDialog } from "@/components/submissions/BulkDialogs";
import { Chronology } from "@/components/submissions/Chronology";
import { ReadyQueue } from "@/components/submissions/ReadyQueue";
import { ScorePanel } from "@/components/submissions/ScorePanel";
import { SubmissionFormDialog } from "@/components/submissions/SubmissionFormDialog";
import { SubmissionsList } from "@/components/submissions/SubmissionsList";
import { Button } from "@/components/ui/button";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useCandidates, useDisplayTimeZone, useScore } from "@/hooks/queries";
import { formatCount } from "@/lib/format";
import { readyQueueParams } from "@/lib/submissions";
import type { Candidate, Submission } from "@/types/api";

const TABS = ["submissions", "queue", "chronology"] as const;
type Tab = (typeof TABS)[number];

export default function SubmissionsPage() {
  const [params, setParams] = useSearchParams();
  const tab: Tab = (TABS as readonly string[]).includes(params.get("tab") ?? "") ? (params.get("tab") as Tab) : "submissions";
  const timeZone = useDisplayTimeZone();
  const { data: score } = useScore();
  const queueParams = useMemo(readyQueueParams, []);
  const queue = useCandidates(queueParams);
  const [dialog, setDialog] = useState<{ candidate?: Candidate; submission?: Submission } | null>(null);
  const [bulkRecord, setBulkRecord] = useState<string | null>(null);
  const [bulkStatus, setBulkStatus] = useState(false);

  return (
    <>
      <PageHeader
        title="Submissions"
        description="Official submissions and the statuses the organizers assign to them"
        actions={
          <>
            <Button variant="outline" onClick={() => setBulkStatus(true)}>
              <ListChecks aria-hidden /> Update statuses
            </Button>
            <Button variant="outline" onClick={() => setBulkRecord("")}>
              <ListPlus aria-hidden /> Record several
            </Button>
            <Button onClick={() => setDialog({})}>
              <Plus aria-hidden /> Record submission
            </Button>
          </>
        }
      />

      <p className="mb-4 flex items-start gap-2 rounded-lg border bg-card px-4 py-3 text-sm text-muted-foreground">
        <Info className="mt-0.5 size-4 shrink-0 text-primary" aria-hidden />
        <span>
          Submit through the official competition form first, then record it here with the exact submission time. IWIT never
          submits to or contacts the competition platform for you; official statuses are entered by hand.
        </span>
      </p>

      <ScorePanel score={score} timeZone={timeZone} />

      <Tabs
        value={tab}
        onValueChange={(value) => setParams(value === "submissions" ? {} : { tab: value }, { replace: true })}
        className="mt-6"
      >
        <TabsList className="h-auto max-w-full flex-wrap justify-start">
          <TabsTrigger value="submissions">Submissions{score ? ` (${formatCount(score.total_submissions)})` : ""}</TabsTrigger>
          <TabsTrigger value="queue">Ready to submit{queue.data ? ` (${formatCount(queue.data.total)})` : ""}</TabsTrigger>
          <TabsTrigger value="chronology">Scoring chronology</TabsTrigger>
        </TabsList>
        <TabsContent value="submissions" className="mt-4">
          <SubmissionsList onEdit={(submission) => setDialog({ submission })} />
        </TabsContent>
        <TabsContent value="queue" className="mt-4">
          <ReadyQueue
            items={queue.data?.items}
            loading={queue.isPending}
            onRecord={(candidate) => setDialog({ candidate })}
            onBulkRecord={(urls) => setBulkRecord(urls)}
          />
        </TabsContent>
        <TabsContent value="chronology" className="mt-4">
          <Chronology score={score} timeZone={timeZone} />
        </TabsContent>
      </Tabs>

      <SubmissionFormDialog
        open={dialog !== null}
        onOpenChange={(open) => !open && setDialog(null)}
        candidate={dialog?.candidate}
        submission={dialog?.submission}
      />
      <BulkRecordDialog open={bulkRecord !== null} onOpenChange={(open) => !open && setBulkRecord(null)} initialUrls={bulkRecord ?? ""} />
      <BulkStatusDialog open={bulkStatus} onOpenChange={setBulkStatus} />
    </>
  );
}
