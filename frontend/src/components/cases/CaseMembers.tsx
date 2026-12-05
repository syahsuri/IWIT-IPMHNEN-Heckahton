import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Plus, RefreshCw, Trash2 } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router";

import { conflictHint, MessageList, Notice, Section, useCaseUpdate } from "@/components/cases/shared";
import { OptionSelect } from "@/components/OptionSelect";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { queryKeys, useCaseCluster, useSignals } from "@/hooks/queries";
import { errorMessage } from "@/lib/errors";
import { cn } from "@/lib/utils";
import { api, ApiError } from "@/services/api";
import type { Case, CaseMember, CandidateSignals, MemberRole } from "@/types/api";

const ROLES: { value: MemberRole; label: string }[] = [
  { value: "seed", label: "Seed" },
  { value: "mirror", label: "Mirror" },
  { value: "member", label: "Member" },
];

export function CaseMembers({ caseData }: { caseData: Case }) {
  const update = useCaseUpdate(caseData);
  const [domain, setDomain] = useState("");
  const save = (members: CaseMember[]) => update.mutate({ members });
  const members = caseData.members;

  return (
    <div className="space-y-4">
      <Section
        title="Cluster members"
        description="Domains the team ties to the seed by shared signals. Only verified, connected domains go into the cluster claim."
      >
        <div className="overflow-x-auto">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Domain</TableHead>
                <TableHead>Role</TableHead>
                <TableHead>Verified</TableHead>
                <TableHead>Candidate</TableHead>
                <TableHead className="w-10">
                  <span className="sr-only">Remove</span>
                </TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {members.map((m, index) => (
                <TableRow key={m.domain}>
                  <TableCell className="font-mono text-xs break-all">{m.domain}</TableCell>
                  <TableCell className="w-32">
                    <OptionSelect
                      size="sm"
                      ariaLabel={`Role of ${m.domain}`}
                      value={m.role}
                      disabled={update.isPending}
                      onValueChange={(role) => save(members.map((x, i) => (i === index ? { ...x, role: role as MemberRole } : x)))}
                      options={ROLES}
                    />
                  </TableCell>
                  <TableCell>
                    <Checkbox
                      aria-label={`${m.domain} verified by a person`}
                      checked={m.verified || m.role === "seed"}
                      disabled={update.isPending || m.role === "seed"}
                      onCheckedChange={(checked) => save(members.map((x, i) => (i === index ? { ...x, verified: checked === true } : x)))}
                    />
                  </TableCell>
                  <TableCell className="font-mono text-xs">
                    {m.candidate_id ? <Link to={`/candidates/${m.candidate_id}`} className="hover:underline">{m.candidate_id}</Link> : "—"}
                  </TableCell>
                  <TableCell>
                    {m.role !== "seed" && (
                      <Button
                        variant="ghost"
                        size="icon-sm"
                        aria-label={`Remove ${m.domain}`}
                        disabled={update.isPending}
                        onClick={() => save(members.filter((_, i) => i !== index))}
                      >
                        <Trash2 aria-hidden />
                      </Button>
                    )}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
        <form
          className="mt-3 flex flex-wrap gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            const value = domain.trim().toLowerCase();
            if (!value) return;
            update.mutate({ members: [...members, { domain: value, role: "member", verified: false, note: "", candidate_id: null }] }, { onSuccess: () => setDomain("") });
          }}
        >
          <Input aria-label="Domain to add" placeholder="mirror-domain.com" className="max-w-xs" value={domain} onChange={(e) => setDomain(e.target.value)} />
          <Button type="submit" size="sm" variant="outline" disabled={update.isPending || !domain.trim()}>
            <Plus aria-hidden /> Add domain
          </Button>
        </form>
        {update.error && <p className="mt-2 text-xs text-destructive">{conflictHint(update.error)}</p>}
      </Section>

      <ClusterCard caseData={caseData} onAdd={(m) => save([...members, m])} pending={update.isPending} />

      <Section title="Signals per domain" description="Passive extractors on the archived page plus public lookups (DoH DNS, RDAP, crt.sh, favicon).">
        <div className="grid gap-3 md:grid-cols-2">
          {members.map((m) => (
            <SignalsPanel key={m.domain} member={m} />
          ))}
        </div>
      </Section>
    </div>
  );
}

function ClusterCard({ caseData, onAdd, pending }: { caseData: Case; onAdd: (m: CaseMember) => void; pending: boolean }) {
  const { data, isPending, error, refetch, isFetching } = useCaseCluster(caseData.id);
  return (
    <Section
      title="Cluster check"
      description="Which KLASTER_* items the shared signals support. Same IP or name servers alone are weak and never make a cluster."
      actions={
        <Button size="sm" variant="ghost" onClick={() => refetch()} disabled={isFetching}>
          <RefreshCw aria-hidden className={cn(isFetching && "animate-spin")} /> Re-check
        </Button>
      }
    >
      {isPending ? (
        <Skeleton className="h-24" />
      ) : error ? (
        <Notice tone="error">{errorMessage(error)}</Notice>
      ) : (
        <div className="space-y-3">
          <ul className="grid gap-1.5 text-xs sm:grid-cols-2">
            {Object.entries(data.supports).map(([code, ok]) => (
              <li key={code} className="rounded-md border px-3 py-2">
                <span className={cn("font-mono font-medium", ok ? "text-success-text" : "text-muted-foreground")}>
                  {ok ? "✓" : "✗"} {code}
                </span>
                <p className="mt-0.5 text-muted-foreground">{data.reasons[code]}</p>
              </li>
            ))}
          </ul>
          <p className="text-xs">
            <span className="text-muted-foreground">Cluster claim: </span>
            <span className="font-mono">{data.cluster_claim.join(", ")}</span>
          </p>
          <MessageList items={data.warnings} tone="warning" />
          {data.shared_signals.length > 0 && (
            <details className="text-xs">
              <summary className="cursor-pointer text-muted-foreground">{data.shared_signals.length} shared signal(s)</summary>
              <ul className="mt-2 space-y-1">
                {data.shared_signals.map((s) => (
                  <li key={`${s.class}:${s.value}`} className="break-all">
                    <span className={cn("font-medium", s.weak && "text-muted-foreground")}>{s.class}</span>
                    {s.weak && " (weak)"}: <span className="font-mono">{s.value}</span> — {s.domains.join(", ")}
                  </li>
                ))}
              </ul>
            </details>
          )}
          {data.suggestions.length > 0 && (
            <div>
              <p className="mb-1.5 text-xs font-medium">Possible mirrors among candidates</p>
              <ul className="divide-y rounded-md border text-xs">
                {data.suggestions.map((s) => (
                  <li key={s.domain} className="flex flex-wrap items-center justify-between gap-2 px-3 py-1.5">
                    <div className="min-w-0">
                      <span className="font-mono">{s.domain}</span>
                      <span className="ml-2 text-muted-foreground break-all">{s.shared.join(", ")}</span>
                    </div>
                    <Button
                      size="sm"
                      variant="outline"
                      disabled={pending}
                      onClick={() => onAdd({ domain: s.domain, candidate_id: s.candidate_id, role: "mirror", verified: false, note: "" })}
                    >
                      Add
                    </Button>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}
    </Section>
  );
}

function SignalsPanel({ member }: { member: CaseMember }) {
  const client = useQueryClient();
  const { data, error, isPending } = useSignals(member.candidate_id);
  const collect = useMutation<CandidateSignals, ApiError, void>({
    mutationFn: () => api.signals.collect(member.candidate_id as string),
    onSuccess: (result) => {
      client.setQueryData(queryKeys.signals(member.candidate_id as string), result);
      void client.invalidateQueries({ queryKey: ["case"] });
    },
  });
  const notCollected = error instanceof ApiError && error.status === 404;
  return (
    <div className="rounded-lg border p-3 text-xs">
      <div className="flex items-center justify-between gap-2">
        <span className="font-mono font-medium break-all">{member.domain}</span>
        {member.candidate_id && (
          <Button size="sm" variant="outline" onClick={() => collect.mutate()} disabled={collect.isPending}>
            {data ? "Re-collect" : "Collect"}
          </Button>
        )}
      </div>
      {!member.candidate_id ? (
        <p className="mt-2 text-muted-foreground">Not a candidate yet: add it as a candidate and run a site check first.</p>
      ) : isPending ? (
        <Skeleton className="mt-2 h-8" />
      ) : notCollected || !data ? (
        <p className="mt-2 text-muted-foreground">{notCollected ? "No signals collected yet." : errorMessage(error)}</p>
      ) : (
        <div className="mt-2 space-y-1.5">
          {data.item_hints.length > 0 ? (
            <ul className="space-y-0.5">
              {data.item_hints.map((h) => (
                <li key={h.code}>
                  <span className="font-mono font-medium">{h.code}</span> <span className="text-muted-foreground">{h.why}</span>
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-muted-foreground">No item hints from these signals.</p>
          )}
          {Object.keys(data.errors).length > 0 && (
            <p className="text-warning-text">Lookups failed: {Object.keys(data.errors).join(", ")}</p>
          )}
          <details>
            <summary className="cursor-pointer text-muted-foreground">Raw signals</summary>
            <pre className="mt-1 max-h-64 overflow-auto rounded bg-muted p-2 text-[11px] whitespace-pre-wrap break-all">
              {JSON.stringify(data.page, null, 1)}
            </pre>
          </details>
        </div>
      )}
      {collect.error && <p className="mt-1 text-destructive">{errorMessage(collect.error)}</p>}
    </div>
  );
}
