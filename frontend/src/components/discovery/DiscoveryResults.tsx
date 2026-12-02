import { useMutation } from "@tanstack/react-query";
import { Plus, TriangleAlert } from "lucide-react";
import { useEffect, useId, useMemo, useState } from "react";
import { Link } from "react-router";

import { FormField } from "@/components/FormField";
import { TriageControls } from "@/components/intel/TriageControls";
import { OptionSelect } from "@/components/OptionSelect";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { useFacets, useInvalidateResearchData } from "@/hooks/queries";
import { useActor } from "@/hooks/useActor";
import { PRIORITIES } from "@/lib/candidates";
import { errorMessage } from "@/lib/errors";
import { cn } from "@/lib/utils";
import { api, type ApiError } from "@/services/api";
import type { AddCandidatesResult, DiscoveryResult, DiscoveryStatus, Priority } from "@/types/api";

export const DISCOVERY_CATEGORIES = ["Judi Online", "Pinjol Ilegal", "Phishing/Penipuan", "Investasi Bodong", "Pornografi"];

const STATUS_LABEL: Record<DiscoveryStatus, string> = {
  new: "New",
  recorded: "Already recorded",
  submitted: "Already submitted",
  invalid: "Invalid",
  ignored: "Ignored",
  shortener: "Shortener",
};
const STATUS_ORDER: DiscoveryStatus[] = ["new", "shortener", "recorded", "submitted", "ignored", "invalid"];
const SELECTABLE = new Set<DiscoveryStatus>(["new", "shortener"]);

/**
 * Classified URLs from a discovery source, with selection and "add as candidates".
 * New URLs are pre-selected; variants of a site the team already has are flagged.
 */
export function DiscoveryResults({ result, defaultSource }: { result: DiscoveryResult; defaultSource: string }) {
  const ids = useId();
  const invalidate = useInvalidateResearchData();
  const { data: facets } = useFacets();
  const [actor] = useActor();
  const rows = result.rows;
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [show, setShow] = useState<DiscoveryStatus | "all">("all");
  const [category, setCategory] = useState("Uncategorized");
  const [source, setSource] = useState(defaultSource);
  const [priority, setPriority] = useState<Priority>("Medium");

  useEffect(() => {
    setSelected(new Set(rows.filter((r) => r.status === "new" && r.related.length === 0 && r.normalized).map((r) => r.normalized as string)));
    setSource(defaultSource);
  }, [rows, defaultSource]);

  const visible = useMemo(() => {
    const filtered = show === "all" ? rows : rows.filter((r) => r.status === show);
    return [...filtered].sort((a, b) => STATUS_ORDER.indexOf(a.status) - STATUS_ORDER.indexOf(b.status));
  }, [rows, show]);
  const selectable = visible.filter((r) => SELECTABLE.has(r.status) && r.normalized);
  const allSelected = selectable.length > 0 && selectable.every((r) => selected.has(r.normalized as string));

  const add = useMutation<AddCandidatesResult, ApiError, void>({
    mutationFn: () =>
      api.discovery.addCandidates({ urls: [...selected], category, discovery_source: source, researcher: actor, priority }),
    onSuccess: () => {
      invalidate();
      setSelected(new Set());
    },
  });

  const categories = [...new Set([...DISCOVERY_CATEGORIES, ...(facets?.categories ?? []), "Uncategorized"])];

  if (rows.length === 0) {
    return <p className="rounded-xl border border-dashed bg-card px-6 py-10 text-center text-sm text-muted-foreground">No URLs found.</p>;
  }

  return (
    <div className="space-y-3">
      <div role="group" aria-label="Show" className="flex flex-wrap items-center gap-1.5 text-xs">
        <FilterChip active={show === "all"} onClick={() => setShow("all")}>
          All {rows.length}
        </FilterChip>
        {STATUS_ORDER.filter((s) => result.counts[s]).map((status) => (
          <FilterChip key={status} active={show === status} onClick={() => setShow(status)}>
            {STATUS_LABEL[status]} {result.counts[status]}
          </FilterChip>
        ))}
      </div>

      <div className="overflow-x-auto rounded-xl border bg-card shadow-xs">
        <table aria-label="Discovered URLs" className="w-full min-w-[720px] text-sm">
          <thead>
            <tr className="border-b text-left text-xs text-muted-foreground">
              <th scope="col" className="h-9 w-10 px-3">
                <Checkbox
                  aria-label="Select all new URLs shown"
                  checked={allSelected}
                  onCheckedChange={(on) => {
                    const next = new Set(selected);
                    for (const r of selectable) {
                      if (on === true) next.add(r.normalized as string);
                      else next.delete(r.normalized as string);
                    }
                    setSelected(next);
                  }}
                />
              </th>
              <th scope="col" className="px-3 font-medium">URL (as recorded)</th>
              <th scope="col" className="px-3 font-medium">Status</th>
              <th scope="col" className="px-3 font-medium">Related records</th>
            </tr>
          </thead>
          <tbody className="divide-y">
            {visible.map((row) => {
              const key = row.normalized ?? row.original;
              const canSelect = SELECTABLE.has(row.status) && row.normalized;
              return (
                <tr key={key + row.status} className={cn(!canSelect && "text-muted-foreground")}>
                  <td className="px-3 py-2">
                    {canSelect && (
                      <Checkbox
                        aria-label={`Select ${key}`}
                        checked={selected.has(key)}
                        onCheckedChange={(on) => {
                          const next = new Set(selected);
                          if (on === true) next.add(key);
                          else next.delete(key);
                          setSelected(next);
                        }}
                      />
                    )}
                  </td>
                  <td className="max-w-[24rem] px-3 py-2">
                    <p className="truncate font-mono text-[13px]" title={row.original}>
                      {row.normalized ?? row.original}
                    </p>
                    {row.seen_at && <p className="text-[11px] text-muted-foreground">Certificate from {row.seen_at}</p>}
                  </td>
                  <td className="px-3 py-2 text-xs">
                    <span className={cn("font-medium", row.status === "new" && "text-success-text")}>{STATUS_LABEL[row.status]}</span>
                    {row.reason && <span className="block text-muted-foreground">{row.reason}</span>}
                    {row.existing_id && (
                      <Link to={`/candidates/${row.existing_id}`} className="text-primary hover:underline">
                        {row.existing_id}
                      </Link>
                    )}
                  </td>
                  <td className="px-3 py-2 text-xs">
                    {row.related.length > 0 && (
                      <span className="flex items-start gap-1 text-warning-text">
                        <TriangleAlert className="mt-px size-3.5 shrink-0" aria-hidden />
                        <span>
                          {row.related.some((r) => r.relation === "path_variant") ? "Same host, other path" : "Other subdomain"} of{" "}
                          {row.related.slice(0, 2).map((r, i) => (
                            <span key={r.kind + r.id}>
                              {i > 0 && ", "}
                              <span className="font-mono">{r.normalized_url}</span> ({r.kind === "submission" ? `submitted, ${r.status}` : r.status})
                            </span>
                          ))}
                          {row.related.length > 2 && ` +${row.related.length - 2}`}
                        </span>
                      </span>
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      <div className="rounded-xl border bg-card p-4 shadow-xs">
        <div className="grid gap-3 sm:grid-cols-4">
          <FormField id={`${ids}-cat`} label="Category">
            <Input id={`${ids}-cat`} list={`${ids}-cats`} value={category} onChange={(e) => setCategory(e.target.value)} />
            <datalist id={`${ids}-cats`}>
              {categories.map((c) => (
                <option key={c} value={c} />
              ))}
            </datalist>
          </FormField>
          <FormField id={`${ids}-src`} label="Discovery source">
            <Input id={`${ids}-src`} value={source} onChange={(e) => setSource(e.target.value)} />
          </FormField>
          <FormField id={`${ids}-prio`} label="Priority">
            <OptionSelect
              id={`${ids}-prio`}
              ariaLabel="Priority"
              value={priority}
              onValueChange={(v) => setPriority(v as Priority)}
              options={PRIORITIES.map((p) => ({ value: p, label: p }))}
            />
          </FormField>
          <div className="flex items-end">
            <Button className="w-full" disabled={selected.size === 0 || add.isPending} onClick={() => add.mutate()}>
              <Plus aria-hidden /> Add {selected.size} as candidates
            </Button>
          </div>
        </div>
        <p className="mt-2 text-xs text-muted-foreground">
          Researcher: {actor || "unassigned (choose “Who is working?” in the top bar)"}. URLs with a related record are not pre-selected:
          the competition counts other paths and subdomains as different links, but the organizers may reject a mere variant.
        </p>
        <div role="status" className="mt-2 text-xs">
          {add.isError && <p className="text-destructive">{errorMessage(add.error)}</p>}
          {add.isSuccess && (
            <div className="space-y-2">
              <p className="text-success-text">
                Added {add.data.created.length} candidate(s)
                {add.data.skipped.length > 0 && `; skipped ${add.data.skipped.length} already recorded or invalid`}.
              </p>
              {add.data.created.length > 0 && (
                <div className="flex flex-wrap items-center gap-2">
                  <span className="text-muted-foreground">Triage the new candidates now:</span>
                  <TriageControls ids={add.data.created.map((c) => c.id)} />
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

function FilterChip({ active, onClick, children }: { active: boolean; onClick: () => void; children: React.ReactNode }) {
  return (
    <button
      type="button"
      aria-pressed={active}
      onClick={onClick}
      className={cn(
        "rounded-full border px-2.5 py-0.5 transition-colors",
        active ? "border-primary bg-primary/10 font-medium text-foreground" : "bg-card text-muted-foreground hover:text-foreground",
      )}
    >
      {children}
    </button>
  );
}
