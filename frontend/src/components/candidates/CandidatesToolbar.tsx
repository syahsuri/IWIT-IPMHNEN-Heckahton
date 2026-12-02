import { Search, X } from "lucide-react";
import { useEffect, useId, useState } from "react";

import { MultiSelectFilter } from "@/components/MultiSelectFilter";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";
import { useDebouncedValue } from "@/hooks/useDebouncedValue";
import {
  activeFilterCount,
  AI_VERDICTS,
  INTERNAL_STATUSES,
  SITE_STATUSES,
  PRIORITIES,
  QUALITIES,
  SUBMISSION_STATUSES,
  type CandidateQuery,
  type ListFilter,
} from "@/lib/candidates";
import { SUBMISSION_STATUS_STYLE } from "@/lib/status";

const asOptions = (values: string[]) => values.map((v) => ({ value: v, label: v }));

/** One filter row above the table; every control scopes the same server query. */
export function CandidatesToolbar({
  query,
  onChange,
  categories,
  researchers,
}: {
  query: CandidateQuery;
  onChange: (patch: Partial<CandidateQuery>) => void;
  categories: string[];
  researchers: string[];
}) {
  const switchId = useId();
  const [search, setSearch] = useState(query.search);
  const debounced = useDebouncedValue(search, 300);

  useEffect(() => setSearch(query.search), [query.search]);
  useEffect(() => {
    if (debounced.trim() !== query.search) onChange({ search: debounced.trim() });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [debounced]);

  const list = (key: ListFilter) => ({
    selected: query[key],
    onChange: (values: string[]) => onChange({ [key]: values }),
  });

  return (
    <div role="group" aria-label="Filters" className="flex flex-wrap items-center gap-2">
      <div className="relative w-full sm:w-72">
        <Search className="pointer-events-none absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-muted-foreground" aria-hidden />
        <input
          type="search"
          aria-label="Search candidates"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          placeholder="Search domain or URL"
          className="h-8 w-full rounded-md border border-input bg-card pr-2 pl-8 text-sm shadow-xs outline-none placeholder:text-muted-foreground focus-visible:border-ring focus-visible:ring-[3px] focus-visible:ring-ring/40"
        />
      </div>
      <MultiSelectFilter label="Category" options={asOptions(categories)} {...list("category")} />
      <MultiSelectFilter
        label="Researcher"
        options={[{ value: "", label: "Unassigned" }, ...asOptions(researchers)]}
        {...list("researcher")}
      />
      <MultiSelectFilter label="Review status" options={asOptions(INTERNAL_STATUSES)} {...list("internal_status")} />
      <MultiSelectFilter
        label="Official status"
        options={SUBMISSION_STATUSES.map((s) => ({ value: s, label: SUBMISSION_STATUS_STYLE[s].label }))}
        {...list("submission_status")}
      />
      <MultiSelectFilter label="Priority" options={asOptions(PRIORITIES)} {...list("priority")} />
      <MultiSelectFilter label="Evidence" options={asOptions(QUALITIES)} {...list("evidence_quality")} />
      <MultiSelectFilter label="Site" options={asOptions(SITE_STATUSES)} {...list("site_status")} />
      <MultiSelectFilter label="AI verdict" options={asOptions(AI_VERDICTS)} {...list("ai_verdict")} />
      <div className="flex items-center gap-2 px-1">
        <Switch id={switchId} checked={query.duplicates_only} onCheckedChange={(on) => onChange({ duplicates_only: on })} />
        <Label htmlFor={switchId} className="text-sm font-normal">
          Internal duplicates only
        </Label>
      </div>
      {activeFilterCount(query) > 0 && (
        <Button
          variant="ghost"
          size="sm"
          className="h-8 text-muted-foreground"
          onClick={() => {
            setSearch("");
            onChange({
              search: "",
              category: [],
              researcher: [],
              internal_status: [],
              submission_status: [],
              priority: [],
              evidence_quality: [],
              site_status: [],
              ai_verdict: [],
              duplicates_only: false,
            });
          }}
        >
          <X aria-hidden /> Clear filters
        </Button>
      )}
    </div>
  );
}
