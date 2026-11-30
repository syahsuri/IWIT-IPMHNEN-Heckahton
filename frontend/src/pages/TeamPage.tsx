import { useMutation } from "@tanstack/react-query";
import { LoaderCircle, Pencil, Plus, Trash2, UserPlus } from "lucide-react";
import { useEffect, useId, useState, type FormEvent } from "react";

import { ConfirmDialog } from "@/components/ConfirmDialog";
import { OutcomeBar } from "@/components/dashboard/OutcomeBar";
import { FormField } from "@/components/FormField";
import { PageHeader } from "@/components/PageHeader";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import { Switch } from "@/components/ui/switch";
import { useFacets, useInvalidateResearchData, useTeam } from "@/hooks/queries";
import { OUTCOMES } from "@/lib/dashboard";
import { errorMessage, fieldErrors } from "@/lib/errors";
import { formatCount } from "@/lib/format";
import { api, type ApiError } from "@/services/api";
import type { TeamMember, TeamMemberInput } from "@/types/api";

const MAX_MEMBERS = 4;

export default function TeamPage() {
  const { data: team, isPending, error } = useTeam();
  const [editing, setEditing] = useState<TeamMember | undefined>();
  const [formOpen, setFormOpen] = useState(false);
  const [removing, setRemoving] = useState<TeamMember | null>(null);
  const invalidate = useInvalidateResearchData();

  const remove = useMutation<void, ApiError, string>({
    mutationFn: (id) => api.team.remove(id),
    onSuccess: () => {
      invalidate();
      setRemoving(null);
    },
  });

  const members = team ?? [];
  const full = members.length >= MAX_MEMBERS;
  const openForm = (member?: TeamMember) => {
    setEditing(member);
    setFormOpen(true);
  };

  return (
    <>
      <PageHeader
        title="Team"
        description="Up to four members. Counts come from the researcher on candidates and the submitter on submissions."
        actions={
          <Button onClick={() => openForm()} disabled={full || isPending}>
            <Plus aria-hidden /> Add member
          </Button>
        }
      />

      <p className="mb-4 text-sm text-muted-foreground">
        {members.length} of {MAX_MEMBERS} members
        {full && <span className="ml-2 text-foreground">· The team is full. Remove a member to add someone new.</span>}
      </p>

      {error && <p role="alert" className="text-sm text-destructive">{errorMessage(error)}</p>}

      {isPending ? (
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          {Array.from({ length: 4 }, (_, i) => (
            <Skeleton key={i} className="h-56 rounded-xl" />
          ))}
        </div>
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          {members.map((member) => (
            <MemberCard
              key={member.id}
              member={member}
              onEdit={() => openForm(member)}
              onRemove={() => {
                remove.reset();
                setRemoving(member);
              }}
            />
          ))}
          {Array.from({ length: Math.max(0, MAX_MEMBERS - members.length) }, (_, i) => (
            <div key={`seat-${i}`} className="grid min-h-56 place-items-center rounded-xl border border-dashed text-center text-sm text-muted-foreground">
              <div>
                <UserPlus className="mx-auto size-5" aria-hidden />
                <p className="mt-2">Open seat</p>
              </div>
            </div>
          ))}
        </div>
      )}

      <MemberDialog open={formOpen} onOpenChange={setFormOpen} member={editing} />
      <ConfirmDialog
        open={removing !== null}
        onOpenChange={(open) => !open && setRemoving(null)}
        title={`Remove ${removing?.name ?? ""} from the team?`}
        description="Their candidates, submissions and evidence keep the name, and appear as “not on team” in performance views."
        confirmLabel="Remove member"
        pending={remove.isPending}
        error={remove.error ? errorMessage(remove.error) : null}
        onConfirm={() => removing && remove.mutate(removing.id)}
      />
    </>
  );
}

function MemberCard({ member, onEdit, onRemove }: { member: TeamMember; onEdit: () => void; onRemove: () => void }) {
  const titleId = useId();
  const { stats } = member;
  const total = stats.valid + stats.pending + stats.rejected + stats.duplicate;
  const segments = OUTCOMES.map((o) => ({ ...o, value: stats[o.key], share: total ? stats[o.key] / total : 0 }));
  return (
    <article aria-labelledby={titleId} className="flex flex-col rounded-xl border bg-card p-5 shadow-xs">
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <h2 id={titleId} className="truncate font-semibold">
            {member.name}
          </h2>
          <p className="text-xs text-muted-foreground">{member.role}</p>
        </div>
        {!member.active && <Badge variant="outline" className="text-[10px]">Inactive</Badge>}
      </div>
      <p className="mt-3 text-xs text-muted-foreground">
        Assigned category{" "}
        {member.assigned_category ? (
          <span className="ml-1 rounded bg-accent px-1.5 py-0.5 text-foreground">{member.assigned_category}</span>
        ) : (
          "—"
        )}
      </p>
      <dl className="mt-4 grid grid-cols-2 gap-3">
        {(
          [
            ["Candidates", stats.candidates],
            ["Submitted", stats.submissions],
            ["Valid", stats.valid],
            ["Points", stats.points],
          ] as const
        ).map(([label, value]) => (
          <div key={label}>
            <dt className="text-xs text-muted-foreground">{label}</dt>
            <dd className="text-lg font-semibold">{formatCount(value)}</dd>
          </div>
        ))}
      </dl>
      <div className="mt-3">
        <OutcomeBar segments={segments} size="thin" />
        <p className="mt-1 text-[11px] text-muted-foreground">
          {stats.pending} pending · {stats.rejected} rejected · {stats.duplicate} external duplicate
        </p>
      </div>
      <div className="mt-auto flex gap-1 pt-4">
        <Button variant="ghost" size="sm" onClick={onEdit} aria-label={`Edit ${member.name}`}>
          <Pencil aria-hidden /> Edit
        </Button>
        <Button variant="ghost" size="sm" onClick={onRemove} aria-label={`Remove ${member.name}`}>
          <Trash2 aria-hidden /> Remove
        </Button>
      </div>
    </article>
  );
}

function MemberDialog({ open, onOpenChange, member }: { open: boolean; onOpenChange: (open: boolean) => void; member?: TeamMember }) {
  const id = useId();
  const initial = (): TeamMemberInput => ({
    name: member?.name ?? "",
    role: member?.role ?? "",
    assigned_category: member?.assigned_category ?? "",
    active: member?.active ?? true,
  });
  const [form, setForm] = useState<TeamMemberInput>(initial);
  const { data: facets } = useFacets();
  const invalidate = useInvalidateResearchData();

  const save = useMutation<TeamMember, ApiError, void>({
    mutationFn: () => {
      const input = {
        ...form,
        name: form.name.trim(),
        role: form.role.trim() || "Researcher",
        assigned_category: form.assigned_category.trim(),
      };
      if (!member) return api.team.create(input);
      const saved = initial();
      const diff = Object.fromEntries(
        Object.entries(input).filter(([k, v]) => saved[k as keyof TeamMemberInput] !== v),
      ) as Partial<TeamMemberInput>;
      return api.team.update(member.id, diff);
    },
    onSuccess: () => {
      invalidate();
      onOpenChange(false);
    },
  });

  useEffect(() => {
    if (open) {
      setForm(initial());
      save.reset();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, member?.id]);

  const errors = fieldErrors(save.error);
  const renamed = member && form.name.trim() && form.name.trim() !== member.name;
  const f = (name: string) => `${id}-${name}`;

  function submit(event: FormEvent) {
    event.preventDefault();
    save.mutate();
  }

  return (
    <Dialog open={open} onOpenChange={(next) => !save.isPending && onOpenChange(next)}>
      <DialogContent className="bg-card">
        <DialogHeader>
          <DialogTitle>{member ? "Edit team member" : "Add team member"}</DialogTitle>
          <DialogDescription>No login is needed; members pick their name in “Acting as”.</DialogDescription>
        </DialogHeader>
        <form id={f("form")} onSubmit={submit} className="grid gap-4" noValidate>
          <FormField id={f("name")} label="Name" required error={errors.name}>
            <Input id={f("name")} value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} className="bg-card" autoFocus />
          </FormField>
          {renamed && (
            <p className="-mt-2 text-xs text-warning-text">
              Renaming also updates this person's candidates, submissions and evidence.
            </p>
          )}
          <FormField id={f("role")} label="Role" error={errors.role}>
            <Input
              id={f("role")}
              value={form.role}
              placeholder="Researcher"
              onChange={(e) => setForm({ ...form, role: e.target.value })}
              className="bg-card"
            />
          </FormField>
          <FormField id={f("category")} label="Assigned category" hint="Research area this person focuses on">
            <Input
              id={f("category")}
              list={f("categories")}
              value={form.assigned_category}
              onChange={(e) => setForm({ ...form, assigned_category: e.target.value })}
              className="bg-card"
            />
            <datalist id={f("categories")}>{facets?.categories.map((c) => <option key={c} value={c} />)}</datalist>
          </FormField>
          <div className="flex items-center gap-2">
            <Switch id={f("active")} checked={form.active} onCheckedChange={(active) => setForm({ ...form, active })} />
            <Label htmlFor={f("active")} className="font-normal">
              Active
            </Label>
          </div>
          {save.error && Object.keys(errors).length === 0 && (
            <p role="alert" className="rounded-md border border-destructive/30 bg-destructive/5 px-3 py-2 text-sm text-destructive">
              {errorMessage(save.error)}
            </p>
          )}
        </form>
        <DialogFooter>
          <Button type="button" variant="outline" onClick={() => onOpenChange(false)} disabled={save.isPending}>
            Cancel
          </Button>
          <Button type="submit" form={f("form")} disabled={save.isPending || !form.name.trim()}>
            {save.isPending && <LoaderCircle className="animate-spin" aria-hidden />}
            Save member
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
