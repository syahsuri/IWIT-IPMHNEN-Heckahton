import { useMutation } from "@tanstack/react-query";
import { RefreshCw } from "lucide-react";
import { useState } from "react";

import { MessageList, Notice, Section } from "@/components/cases/shared";
import { FormField } from "@/components/FormField";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { useCaseEffects, useDisplayTimeZone, useInvalidateCases } from "@/hooks/queries";
import { errorMessage } from "@/lib/errors";
import { formatDateTime } from "@/lib/format";
import { api, ApiError } from "@/services/api";
import type { Case, CaseEffects as Effects, EffectOutcome } from "@/types/api";

const OUTCOME_LABEL: Record<EffectOutcome, string> = {
  nxdomain: "NXDOMAIN",
  blocked: "Block page",
  server_error: "HTTP 5xx",
  active: "Still active",
  parked: "Parked",
  unreachable: "No response",
  error: "Other error",
};

/** Effect verification (T2.2): re-check a submitted seed against its baseline. */
export function CaseEffects({ caseData }: { caseData: Case }) {
  const { data, isPending, error } = useCaseEffects(caseData.id);
  const timeZone = useDisplayTimeZone();
  if (isPending) return <Skeleton className="h-64 rounded-xl" />;
  if (error) return <Notice tone="error">{errorMessage(error)}</Notice>;
  const baseline = data.baseline;
  return (
    <div className="space-y-4">
      <Notice tone="info">
        Each re-check is one public DNS query (dns.google) and one GET of the front page, the same as a site check. Effects are only
        suggested after an abuse report was sent and against the baseline taken at submission; you add the claim yourself.
      </Notice>
      <div className="grid gap-4 lg:grid-cols-3">
        <RecheckCard caseData={caseData} />
        <Section title="Before" description="Baseline recorded with the first submission.">
          {baseline ? (
            <dl className="grid grid-cols-2 gap-2 text-xs">
              <dt className="text-muted-foreground">Submitted</dt>
              <dd className="tabular">{data.submitted_at ? formatDateTime(data.submitted_at, timeZone) : "—"}</dd>
              <dt className="text-muted-foreground">Site status</dt>
              <dd>
                {baseline.site_status ?? "—"} {baseline.http_status ? `(HTTP ${baseline.http_status})` : ""}
              </dd>
              <dt className="text-muted-foreground">First report sent</dt>
              <dd className="tabular">{data.first_action_at ? formatDateTime(data.first_action_at, timeZone) : "—"}</dd>
            </dl>
          ) : (
            <p className="text-sm text-muted-foreground">No submission recorded yet.</p>
          )}
        </Section>
        <EffectsCard data={data} />
      </div>
      <Section title="Re-checks" description={`${data.checks.length} check(s), oldest first. Kept for the audit.`}>
        {data.checks.length === 0 ? (
          <p className="text-sm text-muted-foreground">No re-checks yet.</p>
        ) : (
          <div className="overflow-x-auto">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Checked</TableHead>
                  <TableHead>Result</TableHead>
                  <TableHead>Site</TableHead>
                  <TableHead>DNS (DoH)</TableHead>
                  <TableHead>Network</TableHead>
                  <TableHead>By</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {data.checks.map((c) => (
                  <TableRow key={c.id}>
                    <TableCell className="text-xs tabular">{formatDateTime(c.checked_at, timeZone)}</TableCell>
                    <TableCell className="text-xs font-medium">{OUTCOME_LABEL[c.outcome]}</TableCell>
                    <TableCell className="text-xs">
                      {c.site_status}
                      {c.http_status ? ` · HTTP ${c.http_status}` : ""}
                      {c.note && <div className="text-muted-foreground">{c.note}</div>}
                    </TableCell>
                    <TableCell className="font-mono text-[11px]">{c.dns.status === "ok" ? c.dns.a.join(", ") : c.dns.status}</TableCell>
                    <TableCell className="text-xs">
                      {c.indonesian_network ? "Indonesian" : "not confirmed"}
                      {c.remark && <div className="text-muted-foreground">{c.remark}</div>}
                    </TableCell>
                    <TableCell className="text-xs text-muted-foreground">{c.checked_by || "—"}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
        )}
      </Section>
    </div>
  );
}

function RecheckCard({ caseData }: { caseData: Case }) {
  const invalidate = useInvalidateCases();
  const [indonesian, setIndonesian] = useState(false);
  const [remark, setRemark] = useState("");
  const recheck = useMutation<Effects, ApiError, void>({
    mutationFn: () => api.effects.recheck(caseData.id, { indonesian_network: indonesian, remark }),
    onSuccess: invalidate,
  });
  return (
    <Section title="Re-check now" description="One passive check of the seed, stored with the time and your name.">
      <form
        className="grid gap-3"
        onSubmit={(e) => {
          e.preventDefault();
          recheck.mutate();
        }}
      >
        <label className="flex items-center gap-2 text-xs">
          <Checkbox checked={indonesian} onCheckedChange={(v) => setIndonesian(v === true)} />
          This computer is on an Indonesian connection (needed for ACT_BLOCK)
        </label>
        <FormField id="effect-remark" label="Network / remark">
          <Input id="effect-remark" value={remark} onChange={(e) => setRemark(e.target.value)} placeholder="e.g. IndiHome, Jakarta" />
        </FormField>
        {recheck.error && <p className="text-xs text-destructive">{errorMessage(recheck.error)}</p>}
        <Button type="submit" size="sm" disabled={recheck.isPending}>
          <RefreshCw aria-hidden /> {recheck.isPending ? "Checking…" : "Re-check"}
        </Button>
      </form>
    </Section>
  );
}

function EffectsCard({ data }: { data: Effects }) {
  const found = Object.entries(data.effects);
  return (
    <Section title="After" description={data.reminder}>
      {found.length > 0 ? (
        <ul className="space-y-1 text-xs">
          {found.map(([code, why]) => (
            <li key={code}>
              <span className="font-mono font-medium">{code}</span>: {why}
            </li>
          ))}
        </ul>
      ) : (
        <p className="text-sm text-muted-foreground">No effect shown yet.</p>
      )}
      {data.missing.length > 0 && (
        <div className="mt-3">
          <MessageList items={data.missing} tone="warning" />
        </div>
      )}
    </Section>
  );
}
