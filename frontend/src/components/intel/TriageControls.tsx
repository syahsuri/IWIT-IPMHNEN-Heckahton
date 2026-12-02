import { Bot, LoaderCircle, Radar, Sparkles } from "lucide-react";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { useAIStatus, useInvalidateResearchData } from "@/hooks/queries";
import { errorMessage } from "@/lib/errors";
import { api } from "@/services/api";
import type { TriageItem } from "@/types/api";

const CHUNK = 10;

type Mode = "check" | "assess" | "both";

const LABEL: Record<Mode, string> = { check: "Check sites", assess: "AI assess", both: "Check + AI" };

/**
 * Passive site check and/or AI assessment for the selected candidates. Sent in
 * chunks of ten so progress is visible and one slow site never blocks the rest.
 */
export function TriageControls({ ids, onDone }: { ids: string[]; onDone?: (items: TriageItem[]) => void }) {
  const invalidate = useInvalidateResearchData();
  const { data: ai } = useAIStatus();
  const [running, setRunning] = useState<Mode | null>(null);
  const [progress, setProgress] = useState(0);
  const [summary, setSummary] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const aiReady = ai?.configured === true;

  async function run(mode: Mode) {
    setRunning(mode);
    setProgress(0);
    setSummary(null);
    setError(null);
    const all: TriageItem[] = [];
    try {
      for (let start = 0; start < ids.length; start += CHUNK) {
        const result = await api.intel.triage({
          ids: ids.slice(start, start + CHUNK),
          check_site: mode !== "assess",
          assess: mode !== "check",
        });
        all.push(...result.items);
        setProgress(Math.min(ids.length, start + CHUNK));
        invalidate();
      }
      const live = all.filter((i) => i.site_status === "Live" || i.site_status === "Redirected").length;
      const likely = all.filter((i) => i.ai_verdict === "Likely illegal").length;
      const failed = all.filter((i) => i.error).length;
      const parts = [];
      if (mode !== "assess") parts.push(`${live}/${all.length} reachable`);
      if (mode !== "check") parts.push(`${likely} likely illegal`);
      if (failed) parts.push(`${failed} AI errors`);
      setSummary(parts.join(" · "));
      onDone?.(all);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setRunning(null);
    }
  }

  const aiHint = aiReady ? undefined : "Set IWIT_AI_API_KEY in backend/.env to enable the AI assistant";
  return (
    <div className="flex flex-wrap items-center gap-2">
      <Button size="sm" variant="outline" className="h-8" disabled={running !== null} onClick={() => run("check")}>
        <Radar aria-hidden /> {LABEL.check}
      </Button>
      <Button size="sm" variant="outline" className="h-8" disabled={running !== null || !aiReady} title={aiHint} onClick={() => run("assess")}>
        <Bot aria-hidden /> {LABEL.assess}
      </Button>
      <Button size="sm" className="h-8" disabled={running !== null || !aiReady} title={aiHint} onClick={() => run("both")}>
        <Sparkles aria-hidden /> {LABEL.both}
      </Button>
      <span role="status" className="text-xs">
        {running && (
          <span className="flex items-center gap-1.5 text-muted-foreground">
            <LoaderCircle className="size-3.5 animate-spin" aria-hidden />
            {LABEL[running]}: {progress}/{ids.length}
          </span>
        )}
        {!running && summary && <span className="text-success-text">Done: {summary}</span>}
        {!running && error && <span className="text-destructive">{error}</span>}
      </span>
    </div>
  );
}
