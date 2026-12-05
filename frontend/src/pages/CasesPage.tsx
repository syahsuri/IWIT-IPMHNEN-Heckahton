import { useMutation } from "@tanstack/react-query";
import { Plus, RefreshCw } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router";

import { CaseStatusBadge, Notice, Section } from "@/components/cases/shared";
import { FormField, textareaClass } from "@/components/FormField";
import { OptionSelect } from "@/components/OptionSelect";
import { PageHeader } from "@/components/PageHeader";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Textarea } from "@/components/ui/textarea";
import { useCases, useDisplayTimeZone, useInvalidateCases, useSubmissionLog, useTeamProfile, useTeamScore } from "@/hooks/queries";
import { CATEGORY_CLAIMS, categoryLabel, formatCountdown } from "@/lib/cases";
import { errorMessage } from "@/lib/errors";
import { formatDateTime } from "@/lib/format";
import { api, ApiError } from "@/services/api";
import type { Case, CategoryClaim, TeamProfile } from "@/types/api";

export default function CasesPage() {
  const [createOpen, setCreateOpen] = useState(false);
  return (
    <>
      <PageHeader
        title="Cases"
        description="One case = one seed domain (eTLD+1) = one official submission with its claims.json and dossier PDF."
        actions={
          <Button size="sm" onClick={() => setCreateOpen(true)}>
            <Plus aria-hidden /> New case
          </Button>
        }
      />
      <div className="grid gap-4 lg:grid-cols-3">
        <div className="space-y-4 lg:col-span-2">
          <CasesTable />
        </div>
        <div className="space-y-4">
          <SubmissionStatusCard />
          <EffectRecheckCard />
          <TeamScoreCard />
          <ProfileCard />
        </div>
      </div>
      <CreateCaseDialog open={createOpen} onOpenChange={setCreateOpen} />
    </>
  );
}

function CasesTable() {
  const { data, isPending, error } = useCases();
  const timeZone = useDisplayTimeZone();
  if (isPending) return <Skeleton className="h-64 rounded-xl" />;
  if (error) return <Notice tone="error">{errorMessage(error)}</Notice>;
  return (
    <Section title="All cases" description={`${data.length} case(s). Start one here or from a candidate's page.`}>
      {data.length === 0 ? (
        <p className="text-sm text-muted-foreground">No cases yet. Create one from a seed domain.</p>
      ) : (
        <div className="overflow-x-auto">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Case</TableHead>
                <TableHead>Seed</TableHead>
                <TableHead>Status</TableHead>
                <TableHead className="text-right">Domains</TableHead>
                <TableHead>Claims</TableHead>
                <TableHead>Readiness</TableHead>
                <TableHead>Updated</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {data.map((c) => (
                <TableRow key={c.id}>
                  <TableCell className="font-mono text-xs">
                    <Link to={`/cases/${c.id}`} className="font-medium underline-offset-2 hover:underline">
                      {c.id}
                    </Link>
                  </TableCell>
                  <TableCell>
                    <div className="font-mono text-xs break-all">{c.seed_domain}</div>
                    <div className="text-[11px] text-muted-foreground">{categoryLabel(c.category_claim)}</div>
                  </TableCell>
                  <TableCell>
                    <CaseStatusBadge status={c.status} />
                  </TableCell>
                  <TableCell className="text-right tabular">{c.members}</TableCell>
                  <TableCell className="max-w-48 text-[11px] break-words">{c.claims.join(", ") || "—"}</TableCell>
                  <TableCell className="text-xs">
                    {c.readiness.ready ? (
                      <span className="text-success-text">Ready</span>
                    ) : (
                      <span className="text-muted-foreground">{c.readiness.missing.length} missing</span>
                    )}
                  </TableCell>
                  <TableCell className="text-xs text-muted-foreground tabular">
                    {formatDateTime(c.updated_at, timeZone)}
                    {c.updated_by && <div>{c.updated_by}</div>}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      )}
    </Section>
  );
}

function EffectRecheckCard() {
  const invalidate = useInvalidateCases();
  const [indonesian, setIndonesian] = useState(false);
  const recheck = useMutation<{ checked: number }, ApiError, void>({
    mutationFn: () => api.effects.recheckSubmitted({ indonesian_network: indonesian, remark: "" }),
    onSuccess: invalidate,
  });
  return (
    <Section title="Effect re-checks" description="During the audit: re-check every submitted seed once against its baseline (ACT_NXDOMAIN / ACT_BLOCK).">
      <div className="grid gap-3">
        <label className="flex items-center gap-2 text-xs">
          <Checkbox checked={indonesian} onCheckedChange={(v) => setIndonesian(v === true)} />
          This computer is on an Indonesian connection
        </label>
        <Button size="sm" variant="outline" disabled={recheck.isPending} onClick={() => recheck.mutate()}>
          <RefreshCw aria-hidden /> {recheck.isPending ? "Checking…" : "Re-check submitted cases"}
        </Button>
        {recheck.data && <p className="text-xs text-muted-foreground">{recheck.data.checked} case(s) re-checked. Results are in each case's Effect tab.</p>}
        {recheck.error && <p className="text-xs text-destructive">{errorMessage(recheck.error)}</p>}
      </div>
    </Section>
  );
}

function SubmissionStatusCard() {
  const { data } = useSubmissionLog();
  const status = data?.status;
  const [remaining, setRemaining] = useState(0);
  useEffect(() => {
    if (!status?.next_new_allowed_at) return setRemaining(0);
    const target = new Date(status.next_new_allowed_at).getTime();
    const tick = () => setRemaining(Math.max(0, (target - Date.now()) / 1000));
    tick();
    const timer = setInterval(tick, 1000);
    return () => clearInterval(timer);
  }, [status?.next_new_allowed_at]);
  return (
    <Section title="Submission limits" description="Recorded by the team after submitting on the official platform.">
      {!status ? (
        <Skeleton className="h-12" />
      ) : (
        <dl className="grid grid-cols-2 gap-3 text-sm">
          <div>
            <dt className="text-xs text-muted-foreground">New submissions</dt>
            <dd className="tabular">
              {status.new_submissions} / {status.full_point_limit}
            </dd>
          </div>
          <div>
            <dt className="text-xs text-muted-foreground">Next new submission</dt>
            <dd className="tabular">{remaining > 0 ? `in ${formatCountdown(remaining)}` : "now"}</dd>
          </div>
        </dl>
      )}
    </Section>
  );
}

function TeamScoreCard() {
  const { data } = useTeamScore();
  return (
    <Section title="Team estimate" description={data?.disclaimer}>
      {!data ? (
        <Skeleton className="h-16" />
      ) : (
        <>
          <p className="text-2xl font-semibold tabular">{data.total}</p>
          <p className="text-xs text-muted-foreground">
            {data.rules.full_value_clusters} best clusters in full, later ones ×{data.rules.later_multiplier}.
          </p>
          {data.clusters.length > 0 && (
            <ul className="mt-3 divide-y rounded-md border text-xs">
              {data.clusters.map((row) => (
                <li key={row.case_id} className="flex items-center justify-between gap-2 px-3 py-1.5">
                  <Link to={`/cases/${row.case_id}`} className="font-mono break-all hover:underline">
                    {row.seed_domain}
                  </Link>
                  <span className="tabular" title={row.note}>
                    {row.counted}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </>
      )}
    </Section>
  );
}

function ProfileCard() {
  const { data } = useTeamProfile();
  const [form, setForm] = useState<{ team: string; contact: string; tools: string } | null>(null);
  const current = form ?? { team: data?.team ?? "", contact: data?.contact ?? "", tools: (data?.extra_tools ?? []).join(", ") };
  const save = useMutation<TeamProfile, ApiError, void>({
    mutationFn: () =>
      api.cases.saveProfile({
        team: current.team,
        contact: current.contact,
        extra_tools: current.tools.split(",").map((t) => t.trim()).filter(Boolean),
      }),
    onSuccess: () => setForm(null),
  });
  return (
    <Section title="Team profile" description="Used in every claims.json (team, contact_email, tools_used).">
      <form
        className="grid gap-3"
        onSubmit={(e) => {
          e.preventDefault();
          save.mutate();
        }}
      >
        <FormField id="profile-team" label="Team name">
          <Input id="profile-team" value={current.team} onChange={(e) => setForm({ ...current, team: e.target.value })} />
        </FormField>
        <FormField id="profile-contact" label="Leader contact e-mail">
          <Input id="profile-contact" value={current.contact} onChange={(e) => setForm({ ...current, contact: e.target.value })} />
        </FormField>
        <FormField id="profile-tools" label="Extra tools" hint="Comma separated. IWIT and the public lookups used are added automatically; Netra AI goes in ai_used.">
          <Input id="profile-tools" value={current.tools} onChange={(e) => setForm({ ...current, tools: e.target.value })} />
        </FormField>
        {save.error && <p className="text-xs text-destructive">{errorMessage(save.error)}</p>}
        <Button type="submit" size="sm" variant="outline" disabled={save.isPending || form === null}>
          Save profile
        </Button>
      </form>
    </Section>
  );
}

function CreateCaseDialog({ open, onOpenChange }: { open: boolean; onOpenChange: (open: boolean) => void }) {
  const navigate = useNavigate();
  const invalidate = useInvalidateCases();
  const [seed, setSeed] = useState("");
  const [category, setCategory] = useState<CategoryClaim>("judol");
  const [summary, setSummary] = useState("");
  const create = useMutation<Case, ApiError, void>({
    mutationFn: () => api.cases.create({ seed, category_claim: category, summary }),
    onSuccess: (created) => {
      invalidate();
      onOpenChange(false);
      navigate(`/cases/${created.id}`);
    },
  });
  return (
    <Dialog open={open} onOpenChange={(next) => !create.isPending && onOpenChange(next)}>
      <DialogContent className="bg-card sm:max-w-lg">
        <DialogHeader>
          <DialogTitle>New case</DialogTitle>
          <DialogDescription>The seed is stored as its registrable domain (eTLD+1), e.g. https://www.a.example.co.id/x → example.co.id.</DialogDescription>
        </DialogHeader>
        <form
          id="create-case"
          className="grid gap-3"
          onSubmit={(e) => {
            e.preventDefault();
            create.mutate();
          }}
        >
          <FormField id="case-seed" label="Seed URL or domain" required error={create.error ? errorMessage(create.error) : undefined}>
            <Input id="case-seed" value={seed} onChange={(e) => setSeed(e.target.value)} autoFocus />
          </FormField>
          <FormField id="case-category" label="Category claim">
            <OptionSelect
              id="case-category"
              value={category}
              onValueChange={(v) => setCategory(v as CategoryClaim)}
              options={CATEGORY_CLAIMS}
            />
          </FormField>
          <FormField id="case-summary" label="Summary">
            <Textarea id="case-summary" className={textareaClass} value={summary} onChange={(e) => setSummary(e.target.value)} />
          </FormField>
        </form>
        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)} disabled={create.isPending}>
            Cancel
          </Button>
          <Button type="submit" form="create-case" disabled={create.isPending || seed.trim().length < 3}>
            Create case
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
