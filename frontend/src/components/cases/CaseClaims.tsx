import { useMutation } from "@tanstack/react-query";
import { Plus, Search, Trash2 } from "lucide-react";
import { useMemo, useState } from "react";

import { conflictHint, MessageList, Notice, Section, useCaseUpdate } from "@/components/cases/shared";
import { FormField } from "@/components/FormField";
import { OptionSelect } from "@/components/OptionSelect";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { Textarea } from "@/components/ui/textarea";
import { useAbuseReports, useCaseScore, useIntel, useItemCodes } from "@/hooks/queries";
import { errorMessage } from "@/lib/errors";
import { cn } from "@/lib/utils";
import { api, ApiError } from "@/services/api";
import type { AbuseReport, Case, CaseClaim, CaseMember, ItemCode, QuoteCheck, RawSearchHit } from "@/types/api";

const emptyClaim = (item_code: string, evidence_ref = ""): CaseClaim => ({
  item_code,
  evidence_ref,
  quote: "",
  raw_sha256: "",
  ref_id: "",
  evidence_page: null,
  note: "",
});

export function CaseClaims({ caseData }: { caseData: Case }) {
  const update = useCaseUpdate(caseData);
  const { data: catalog } = useItemCodes();
  const { data: abuse } = useAbuseReports(caseData.id);
  const tickets = (abuse?.reports ?? []).filter((r) => r.ticket_number);
  const [draft, setDraft] = useState<CaseClaim[] | null>(null);
  const claims = draft ?? caseData.claims;
  const byCode = useMemo(() => new Map((catalog ?? []).map((i) => [i.code, i])), [catalog]);
  const [newCode, setNewCode] = useState<string | undefined>(undefined);

  const change = (index: number, patch: Partial<CaseClaim>) => setDraft(claims.map((c, i) => (i === index ? { ...c, ...patch } : c)));
  const add = (claim: CaseClaim) => setDraft([...claims, claim]);
  const options = (catalog ?? [])
    .filter((i) => i.allowed && !claims.some((c) => c.item_code === i.code))
    .map((i) => ({ value: i.code, label: `${i.code} · ${i.points} pt · ${i.cls}` }));

  return (
    <div className="grid gap-4 xl:grid-cols-3">
      <div className="space-y-4 xl:col-span-2">
        <Section
          title="Claims"
          description="Each claim needs evidence: a screenshot, a verbatim quote from the archived raw response, or a signal. The organizers re-check quotes against the raw response."
          actions={
            draft && (
              <>
                <Button size="sm" variant="ghost" onClick={() => setDraft(null)} disabled={update.isPending}>
                  Discard
                </Button>
                <Button size="sm" onClick={() => update.mutate({ claims }, { onSuccess: () => setDraft(null) })} disabled={update.isPending}>
                  Save claims
                </Button>
              </>
            )
          }
        >
          {update.error && (
            <div className="mb-3">
              <Notice tone="error">{conflictHint(update.error)}</Notice>
            </div>
          )}
          {claims.length === 0 && <p className="text-sm text-muted-foreground">No claims yet. Add item codes the evidence supports.</p>}
          <ol className="space-y-3">
            {claims.map((claim, index) => (
              <li key={`${claim.item_code}-${index}`}>
                <ClaimEditor
                  claim={claim}
                  item={byCode.get(claim.item_code)}
                  members={caseData.members}
                  tickets={tickets}
                  onChange={(patch) => change(index, patch)}
                  onRemove={() => setDraft(claims.filter((_, i) => i !== index))}
                />
              </li>
            ))}
          </ol>
          <div className="mt-4 flex flex-wrap items-end gap-2">
            <div className="w-full max-w-sm">
              <OptionSelect ariaLabel="Item code to add" placeholder="Choose an item code…" value={newCode} onValueChange={setNewCode} options={options} />
            </div>
            <Button
              size="sm"
              variant="outline"
              disabled={!newCode}
              onClick={() => {
                if (newCode) add(emptyClaim(newCode));
                setNewCode(undefined);
              }}
            >
              <Plus aria-hidden /> Add claim
            </Button>
          </div>
        </Section>
      </div>
      <ScorePanel caseData={caseData} claims={claims} onAdd={(code, why) => add(emptyClaim(code, why.slice(0, 500)))} dirty={draft !== null} />
    </div>
  );
}

function ClaimEditor({
  claim,
  item,
  members,
  tickets,
  onChange,
  onRemove,
}: {
  claim: CaseClaim;
  item?: ItemCode;
  members: CaseMember[];
  tickets: AbuseReport[];
  onChange: (patch: Partial<CaseClaim>) => void;
  onRemove: () => void;
}) {
  const id = `claim-${claim.item_code}`;
  const [picker, setPicker] = useState(false);
  return (
    <div className="rounded-lg border p-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <span className="font-mono text-sm font-semibold">{claim.item_code}</span>
          {item ? (
            <span className="ml-2 text-xs text-muted-foreground">
              {item.points} pt · {item.cls} · {item.group}
              {item.milestone && " · milestone (max, not sum)"}
            </span>
          ) : (
            <span className="ml-2 text-xs text-destructive">Unknown item code</span>
          )}
          {claim.evidence_page ? <span className="ml-2 text-xs text-muted-foreground">dossier p.{claim.evidence_page}</span> : null}
        </div>
        <Button variant="ghost" size="icon-sm" aria-label={`Remove claim ${claim.item_code}`} onClick={onRemove}>
          <Trash2 aria-hidden />
        </Button>
      </div>
      {item?.basis && <p className="mt-1 text-xs text-muted-foreground">{item.basis}</p>}
      <div className="mt-3 grid gap-3 sm:grid-cols-2">
        <FormField id={`${id}-ref`} label="Evidence reference" hint="screenshot:<sha> · raw:<sha>@<offset> · signal:<kind> · short text">
          <Input id={`${id}-ref`} value={claim.evidence_ref} onChange={(e) => onChange({ evidence_ref: e.target.value })} />
        </FormField>
        {item?.needs_ref_id ? (
          <FormField id={`${id}-refid`} label="Ticket / aduan number" hint="Copy it exactly from the provider's reply. Never invent one.">
            <Input id={`${id}-refid`} value={claim.ref_id} onChange={(e) => onChange({ ref_id: e.target.value })} />
            {tickets
              .filter((t) => (claim.item_code === "ACT_ADUAN") === (t.kind === "komdigi"))
              .map((t) => (
                <Button
                  key={t.id}
                  type="button"
                  size="sm"
                  variant="ghost"
                  className="justify-start"
                  onClick={() => onChange({ ref_id: t.ticket_number, note: `Ticket from ${t.provider} (${t.id})` })}
                >
                  Use {t.ticket_number} ({t.provider})
                </Button>
              ))}
          </FormField>
        ) : (
          <FormField id={`${id}-note`} label="Note">
            <Input id={`${id}-note`} value={claim.note} onChange={(e) => onChange({ note: e.target.value })} />
          </FormField>
        )}
        <FormField id={`${id}-quote`} label="Verbatim quote" className="sm:col-span-2" hint={claim.raw_sha256 ? `From raw ${claim.raw_sha256.slice(0, 12)}…` : "Pick it from an archived raw response so it passes the quote test."}>
          <Textarea id={`${id}-quote`} className="min-h-14 bg-card font-mono text-xs" value={claim.quote} onChange={(e) => onChange({ quote: e.target.value })} />
        </FormField>
        {item?.needs_ref_id && (
          <FormField id={`${id}-note`} label="Note" className="sm:col-span-2" hint="e.g. which provider issued the ticket.">
            <Input id={`${id}-note`} value={claim.note} onChange={(e) => onChange({ note: e.target.value })} />
          </FormField>
        )}
      </div>
      <Button size="sm" variant="ghost" className="mt-2" onClick={() => setPicker((v) => !v)}>
        <Search aria-hidden /> {picker ? "Hide quote picker" : "Find a quote in the raw response"}
      </Button>
      {picker && (
        <QuotePicker
          members={members}
          sha={claim.raw_sha256}
          quote={claim.quote}
          onPick={(quote, sha, offset) => onChange({ quote, raw_sha256: sha, evidence_ref: claim.evidence_ref || `raw:${sha}@${offset}` })}
          onSha={(sha) => onChange({ raw_sha256: sha })}
        />
      )}
    </div>
  );
}

function RawSourceButton({ member, onSha }: { member: CaseMember; onSha: (sha: string) => void }) {
  const { data } = useIntel(member.candidate_id as string);
  const sha = data?.site?.raw_sha256;
  if (!sha) return null;
  return (
    <Button size="sm" variant="outline" onClick={() => onSha(sha)}>
      Raw of {member.domain}
    </Button>
  );
}

function QuotePicker({
  members,
  sha,
  quote,
  onPick,
  onSha,
}: {
  members: CaseMember[];
  sha: string;
  quote: string;
  onPick: (quote: string, sha: string, offset: number) => void;
  onSha: (sha: string) => void;
}) {
  const [q, setQ] = useState("");
  const search = useMutation<RawSearchHit[], ApiError, void>({ mutationFn: () => api.raw.search(sha, q) });
  const check = useMutation<QuoteCheck, ApiError, void>({ mutationFn: () => api.raw.checkQuote(sha, quote) });
  return (
    <div className="mt-2 space-y-2 rounded-md bg-muted/50 p-3 text-xs">
      <div className="flex flex-wrap gap-2">
        {members.filter((m) => m.candidate_id).map((m) => (
          <RawSourceButton key={m.domain} member={m} onSha={onSha} />
        ))}
      </div>
      <Input aria-label="Raw response sha256" placeholder="sha256 of the archived raw response" className="font-mono text-xs" value={sha} onChange={(e) => onSha(e.target.value.trim())} />
      <form
        className="flex gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          if (sha && q.trim().length >= 2) search.mutate();
        }}
      >
        <Input aria-label="Word to find in the raw response" placeholder="e.g. deposit, slot gacor, BCA" value={q} onChange={(e) => setQ(e.target.value)} />
        <Button type="submit" size="sm" variant="outline" disabled={!sha || q.trim().length < 2 || search.isPending}>
          Search
        </Button>
        <Button type="button" size="sm" variant="outline" disabled={!sha || !quote || check.isPending} onClick={() => check.mutate()}>
          Check quote
        </Button>
      </form>
      {search.error && <p className="text-destructive">{errorMessage(search.error)}</p>}
      {search.data && (
        <ul className="max-h-64 space-y-1 overflow-auto">
          {search.data.length === 0 && <li className="text-muted-foreground">Not found in this response.</li>}
          {search.data.map((hit) => (
            <li key={hit.offset} className="flex items-start justify-between gap-2 rounded border bg-card p-2">
              <code className="min-w-0 break-all whitespace-pre-wrap">{hit.context}</code>
              <div className="flex shrink-0 flex-col gap-1">
                <Button size="sm" variant="ghost" onClick={() => onPick(hit.match, sha, hit.offset)}>
                  Use word
                </Button>
                <Button size="sm" variant="ghost" onClick={() => onPick(hit.context, sha, hit.offset)}>
                  Use snippet
                </Button>
              </div>
            </li>
          ))}
        </ul>
      )}
      {check.error && <p className="text-destructive">{errorMessage(check.error)}</p>}
      {check.data && (
        <p className={cn(check.data.ok ? "text-success-text" : "text-destructive")}>
          {check.data.ok ? `Verbatim match (${check.data.occurrences}×, offset ${check.data.offset}).` : check.data.message}
        </p>
      )}
    </div>
  );
}

function ScorePanel({
  caseData,
  claims,
  onAdd,
  dirty,
}: {
  caseData: Case;
  claims: CaseClaim[];
  onAdd: (code: string, why: string) => void;
  dirty: boolean;
}) {
  const { data, isPending, error } = useCaseScore(caseData.id);
  const claimed = new Set(claims.map((c) => c.item_code));
  return (
    <Section title="Score estimate" description={dirty ? "Shows the saved claims; save to update." : "Deterministic, from item_codes.json. Not AI."}>
      {isPending ? (
        <Skeleton className="h-32" />
      ) : error ? (
        <Notice tone="error">{errorMessage(error)}</Notice>
      ) : (
        <div className="space-y-3 text-xs">
          <p>
            <span className="text-2xl font-semibold tabular">{data.claimed.total}</span>
            <span className="text-muted-foreground"> / {data.claimed.cap} (before cap {data.claimed.before_cap})</span>
          </p>
          {data.claimed.lines.length > 0 && (
            <ul className="divide-y rounded-md border">
              {data.claimed.lines.map((line) => (
                <li key={line.code} className="flex justify-between gap-2 px-2.5 py-1.5" title={line.reason}>
                  <span className="font-mono">{line.code}</span>
                  <span className={cn("tabular", line.counted === 0 && "text-muted-foreground line-through")}>
                    {line.counted} / {line.points}
                  </span>
                </li>
              ))}
            </ul>
          )}
          <MessageList items={data.notes} tone="warning" />
          {data.evidenced_unclaimed.length > 0 && (
            <div>
              <p className="mb-1 font-medium">Evidenced but not claimed</p>
              <p className="mb-1.5 text-muted-foreground">Suggested safest set: {data.suggested.codes.join(", ") || "—"} ({data.suggested.total} pt). You decide what to claim.</p>
              <ul className="space-y-1">
                {data.evidenced_unclaimed.map((u) => (
                  <li key={u.code} className="flex items-start justify-between gap-2 rounded border p-2">
                    <div className="min-w-0">
                      <span className="font-mono font-medium">{u.code}</span>
                      <p className="text-muted-foreground break-words">{u.why}</p>
                    </div>
                    <Button size="sm" variant="outline" disabled={claimed.has(u.code)} onClick={() => onAdd(u.code, u.why)}>
                      Add
                    </Button>
                  </li>
                ))}
              </ul>
            </div>
          )}
          <p className="text-muted-foreground">{data.disclaimer}</p>
        </div>
      )}
    </Section>
  );
}
