import { ChevronDown } from "lucide-react";
import { useId, useState } from "react";

import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { cn } from "@/lib/utils";

export interface FilterOption {
  value: string;
  label: string;
}

/** Popover with a checkbox per option. Long lists get a type-to-narrow box. */
export function MultiSelectFilter({
  label,
  options,
  selected,
  onChange,
}: {
  label: string;
  options: FilterOption[];
  selected: string[];
  onChange: (values: string[]) => void;
}) {
  const id = useId();
  const [needle, setNeedle] = useState("");
  const visible = options.filter((o) => o.label.toLowerCase().includes(needle.trim().toLowerCase()));
  const toggle = (value: string, on: boolean) =>
    onChange(on ? [...selected, value] : selected.filter((v) => v !== value));

  return (
    <Popover>
      <PopoverTrigger asChild>
        <Button
          variant="outline"
          size="sm"
          className={cn("h-8 gap-1.5 bg-card font-normal", selected.length > 0 && "border-ring/60 bg-accent")}
        >
          {label}
          {selected.length > 0 && (
            <span className="rounded bg-primary px-1.5 text-[11px] font-medium text-primary-foreground">{selected.length}</span>
          )}
          <ChevronDown className="size-3.5 text-muted-foreground" aria-hidden />
        </Button>
      </PopoverTrigger>
      <PopoverContent align="start" className="w-60 p-2">
        {options.length > 8 && (
          <Input
            value={needle}
            onChange={(e) => setNeedle(e.target.value)}
            placeholder={`Find ${label.toLowerCase()}…`}
            aria-label={`Find ${label.toLowerCase()}`}
            className="mb-2 h-8"
          />
        )}
        <ul className="max-h-64 space-y-0.5 overflow-y-auto">
          {visible.length === 0 && <li className="px-2 py-1.5 text-xs text-muted-foreground">No options</li>}
          {visible.map((option, index) => {
            const optionId = `${id}-${index}`;
            return (
              <li key={option.value} className="flex items-center gap-2 rounded px-2 py-1.5 hover:bg-accent">
                <Checkbox
                  id={optionId}
                  checked={selected.includes(option.value)}
                  onCheckedChange={(state) => toggle(option.value, state === true)}
                />
                <Label htmlFor={optionId} className="flex-1 cursor-pointer text-sm font-normal">
                  {option.label}
                </Label>
              </li>
            );
          })}
        </ul>
        {selected.length > 0 && (
          <Button variant="ghost" size="sm" className="mt-1 w-full" onClick={() => onChange([])}>
            Clear {label.toLowerCase()}
          </Button>
        )}
      </PopoverContent>
    </Popover>
  );
}
