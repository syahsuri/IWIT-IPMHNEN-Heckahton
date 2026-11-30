import { useMutation, useQueryClient } from "@tanstack/react-query";
import { LoaderCircle, Pencil, Plus, Scale, Search, Trash2, Upload } from "lucide-react";
import { useEffect, useId, useMemo, useState, type FormEvent } from "react";
import { Link } from "react-router";

import { ConfirmDialog } from "@/components/ConfirmDialog";
import { SourceLink } from "@/components/evidence/EvidenceList";
import { FormField, textareaClass } from "@/components/FormField";
import { OptionSelect } from "@/components/OptionSelect";
import { PageHeader } from "@/components/PageHeader";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";
import { Textarea } from "@/components/ui/textarea";
import { useDashboard, useSources, useTeam } from "@/hooks/queries";
import { useDebouncedValue } from "@/hooks/useDebouncedValue";
import { errorMessage, fieldErrors } from "@/lib/errors";
import { formatCount } from "@/lib/format";
import { api, type ApiError } from "@/services/api";
import type { ResearchSource, ResearchSourceInput, SourceType } from "@/types/api";

const SOURCE_TYPES: SourceType[] = [
  "Search Engine",
  "Government Advisory",
  "Official Report",
  "News Publication",
  "Security Research Directory",
  "Other",
];
const ALL = "__all";

export default function ResearchPage() {
  return (
    <>
      <PageHeader
        title="Research"
        description="Lawful public sources and how research is organized across the team"
        actions={
          <Button asChild variant="outline">
            <Link to="/candidates/import">
              <Upload aria-hidden /> Import candidates (CSV / Excel)
            </Link>
          </Button>
        }
      />
      <LawfulResearchNotice />
      <div className="mt-6 grid gap-4 xl:grid-cols-3">
        <SourcesSection className="xl:col-span-2" />
        <CategoriesSection />
      </div>
    </>
  );
}

function LawfulResearchNotice() {
  return (
    <div className="flex gap-3 rounded-xl border bg-card p-4 shadow-xs">
      <Scale className="mt-0.5 size-5 shrink-0 text-primary" aria-hidden />
      <div className="text-sm">
        <p className="font-medium">Lawful public sources only</p>
        <p className="mt-1 text-muted-foreground">
          Use search engines, government advisories, official reports, news publications and public security research
          directories. Respect each site's terms, robots.txt and rate limits. No bulk scraping, no logging in to suspect sites,
          no probing or scanning. IWIT never visits candidate websites for you; a site is only assessed on documented evidence
          and human review.
        </p>
      </div>
    </div>
  );
}

function SourcesSection({ className }: { className?: string }) {
  const headingId = useId();
  const [type, setType] = useState<string>(ALL);
  const [search, setSearch] = useState("");
  const debounced = useDebouncedValue(search.trim(), 300);
  const params = useMemo(() => {
    const p = new URLSearchParams();
    if (type !== ALL) p.set("source_type", type);
    if (debounced) p.set("search", debounced);
    return p;
  }, [type, debounced]);
  const { data: sources = [], isPending, error } = useSources(params);
  const [formOpen, setFormOpen] = useState(false);
  const [editing, setEditing] = useState<ResearchSource | undefined>();
  const [deleting, setDeleting] = useState<ResearchSource | null>(null);
  const client = useQueryClient();

  const remove = useMutation<void, ApiError, string>({
    mutationFn: (id) => api.sources.remove(id),
    onSuccess: () => {
      void client.invalidateQueries({ queryKey: ["sources"] });
      setDeleting(null);
    },
  });

  return (
    <section aria-labelledby={headingId} className={`rounded-xl border bg-card p-5 shadow-xs ${className ?? ""}`}>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 id={headingId} className="text-sm font-semibold">
            Public sources
          </h2>
          <p className="mt-0.5 text-xs text-muted-foreground">Where the team looks for candidates and evidence</p>
        </div>
        <Button
          size="sm"
          onClick={() => {
            setEditing(undefined);
            setFormOpen(true);
          }}
        >
          <Plus aria-hidden /> Add source
        </Button>
      </div>

      <div className="mt-4 flex flex-wrap gap-2">
        <div className="relative w-full sm:w-64">
          <Search className="pointer-events-none absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-muted-foreground" aria-hidden />
          <Input
            type="search"
            aria-label="Search sources"
            placeholder="Search name, URL or notes"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="h-8 bg-card pl-8"
          />
        </div>
        <OptionSelect
          ariaLabel="Source type"
          size="sm"
          className="w-56"
          value={type}
          onValueChange={setType}
          options={[{ value: ALL, label: "All types" }, ...SOURCE_TYPES.map((t) => ({ value: t, label: t }))]}
        />
      </div>

      {error && <p role="alert" className="mt-4 text-sm text-destructive">{errorMessage(error)}</p>}

      <div className="mt-4 overflow-x-auto">
        <table aria-label="Public sources" className="w-full min-w-[640px] text-sm">
          <thead>
            <tr className="border-b text-left text-xs text-muted-foreground">
              <th scope="col" className="py-2 pr-3 font-medium">Source</th>
              <th scope="col" className="px-3 py-2 font-medium">Type</th>
              <th scope="col" className="px-3 py-2 font-medium">Link</th>
              <th scope="col" className="px-3 py-2 font-medium">Status</th>
              <th scope="col" className="py-2 pl-3"><span className="sr-only">Actions</span></th>
            </tr>
          </thead>
          <tbody>
            {sources.map((source) => (
              <tr key={source.id} className="border-b align-top last:border-0">
                <td className="py-2.5 pr-3">
                  <p className="font-medium">{source.name}</p>
                  {source.description && <p className="text-xs text-muted-foreground">{source.description}</p>}
                  {source.notes && <p className="mt-0.5 text-xs whitespace-pre-line text-muted-foreground">{source.notes}</p>}
                </td>
                <td className="px-3 py-2.5 text-xs whitespace-nowrap">{source.source_type}</td>
                <td className="max-w-56 px-3 py-2.5 text-xs">{source.url ? <SourceLink url={source.url} /> : "—"}</td>
                <td className="px-3 py-2.5">
                  <Badge variant="outline" className="text-[11px] font-normal">
                    {source.active ? "Active" : "Inactive"}
                  </Badge>
                </td>
                <td className="py-2.5 pl-3 text-right whitespace-nowrap">
                  <Button
                    variant="ghost"
                    size="icon-sm"
                    aria-label={`Edit ${source.name}`}
                    onClick={() => {
                      setEditing(source);
                      setFormOpen(true);
                    }}
                  >
                    <Pencil aria-hidden />
                  </Button>
                  <Button
                    variant="ghost"
                    size="icon-sm"
                    aria-label={`Delete ${source.name}`}
                    onClick={() => {
                      remove.reset();
                      setDeleting(source);
                    }}
                  >
                    <Trash2 aria-hidden />
                  </Button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {!isPending && sources.length === 0 && (
        <p className="py-8 text-center text-sm text-muted-foreground">
          {params.toString() ? "No sources match." : "No sources registered yet."}
        </p>
      )}

      <SourceDialog open={formOpen} onOpenChange={setFormOpen} source={editing} />
      <ConfirmDialog
        open={deleting !== null}
        onOpenChange={(open) => !open && setDeleting(null)}
        title="Delete source?"
        description={`“${deleting?.name ?? ""}” will be removed from the registry. A backup is kept.`}
        confirmLabel="Delete source"
        pending={remove.isPending}
        error={remove.error ? errorMessage(remove.error) : null}
        onConfirm={() => deleting && remove.mutate(deleting.id)}
      />
    </section>
  );
}

function SourceDialog({ open, onOpenChange, source }: { open: boolean; onOpenChange: (open: boolean) => void; source?: ResearchSource }) {
  const id = useId();
  const client = useQueryClient();
  const initial = (): ResearchSourceInput => ({
    name: source?.name ?? "",
    url: source?.url ?? "",
    source_type: source?.source_type ?? "Other",
    description: source?.description ?? "",
    notes: source?.notes ?? "",
    active: source?.active ?? true,
  });
  const [form, setForm] = useState<ResearchSourceInput>(initial);

  const save = useMutation<ResearchSource, ApiError, void>({
    mutationFn: () => {
      const input: ResearchSourceInput = {
        ...form,
        name: form.name.trim(),
        url: form.url.trim(),
        description: form.description.trim(),
        notes: form.notes.trim(),
      };
      if (!source) return api.sources.create(input);
      const saved = initial();
      const diff = Object.fromEntries(
        Object.entries(input).filter(([k, v]) => saved[k as keyof ResearchSourceInput] !== v),
      ) as Partial<ResearchSourceInput>;
      return api.sources.update(source.id, diff);
    },
    onSuccess: () => {
      void client.invalidateQueries({ queryKey: ["sources"] });
      onOpenChange(false);
    },
  });

  useEffect(() => {
    if (open) {
      setForm(initial());
      save.reset();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, source?.id]);

  const errors = fieldErrors(save.error);
  const f = (name: string) => `${id}-${name}`;
  function submit(event: FormEvent) {
    event.preventDefault();
    save.mutate();
  }

  return (
    <Dialog open={open} onOpenChange={(next) => !save.isPending && onOpenChange(next)}>
      <DialogContent className="bg-card sm:max-w-lg">
        <DialogHeader>
          <DialogTitle>{source ? "Edit source" : "Add source"}</DialogTitle>
          <DialogDescription>Register a lawful public source the team uses.</DialogDescription>
        </DialogHeader>
        <form id={f("form")} onSubmit={submit} className="grid gap-4" noValidate>
          <FormField id={f("name")} label="Name" required error={errors.name}>
            <Input id={f("name")} value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} className="bg-card" autoFocus />
          </FormField>
          <FormField id={f("url")} label="URL" error={errors.url}>
            <Input id={f("url")} type="url" placeholder="https://" value={form.url} onChange={(e) => setForm({ ...form, url: e.target.value })} className="bg-card" />
          </FormField>
          <FormField id={f("type")} label="Source type">
            <OptionSelect
              id={f("type")}
              value={form.source_type}
              onValueChange={(v) => setForm({ ...form, source_type: v as SourceType })}
              options={SOURCE_TYPES.map((t) => ({ value: t, label: t }))}
            />
          </FormField>
          <FormField id={f("description")} label="Description">
            <Input id={f("description")} value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} className="bg-card" />
          </FormField>
          <FormField id={f("notes")} label="Notes" hint="Usage rules, rate limits, what to look for">
            <Textarea id={f("notes")} value={form.notes} onChange={(e) => setForm({ ...form, notes: e.target.value })} className={textareaClass} />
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
            Save source
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

/** Categories in use, how many candidates each has, and who is assigned to it. */
function CategoriesSection() {
  const headingId = useId();
  const { data: dashboard } = useDashboard();
  const { data: team = [] } = useTeam();

  const rows = useMemo(() => {
    const counts = new Map((dashboard?.by_category ?? []).map((c) => [c.category, c.count]));
    for (const member of team) {
      if (member.assigned_category && !counts.has(member.assigned_category)) counts.set(member.assigned_category, 0);
    }
    return [...counts.entries()]
      .map(([category, count]) => ({
        category,
        count,
        members: team.filter((m) => m.assigned_category.trim().toLowerCase() === category.toLowerCase()).map((m) => m.name),
      }))
      .sort((a, b) => b.count - a.count || a.category.localeCompare(b.category));
  }, [dashboard, team]);

  return (
    <section aria-labelledby={headingId} className="rounded-xl border bg-card p-5 shadow-xs">
      <h2 id={headingId} className="text-sm font-semibold">
        Research categories
      </h2>
      <p className="mt-0.5 text-xs text-muted-foreground">Candidate counts and the members assigned to each area</p>
      {rows.length === 0 ? (
        <p className="mt-6 text-center text-sm text-muted-foreground">Categories appear as candidates are recorded.</p>
      ) : (
        <ul className="mt-4 divide-y">
          {rows.map((row) => (
            <li key={row.category} aria-label={row.category} className="flex items-center justify-between gap-3 py-2.5">
              <div className="min-w-0">
                <p className="truncate text-sm font-medium">{row.category}</p>
                <p className="text-xs text-muted-foreground">{row.members.length ? row.members.join(", ") : "No one assigned"}</p>
              </div>
              <div className="flex shrink-0 items-center gap-3">
                <span className="tabular text-sm font-semibold">{formatCount(row.count)}</span>
                <Link
                  to={`/candidates?${new URLSearchParams({ category: row.category })}`}
                  className="text-xs text-primary hover:underline"
                  aria-label={`View candidates in ${row.category}`}
                >
                  View candidates
                </Link>
              </div>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
