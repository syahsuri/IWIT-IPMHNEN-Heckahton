import { useMutation } from "@tanstack/react-query";
import { CircleCheck, CircleX, LoaderCircle, Search, TriangleAlert } from "lucide-react";
import { useState, type FormEvent } from "react";

import { Popover, PopoverAnchor, PopoverContent } from "@/components/ui/popover";
import { formatDateTime } from "@/lib/format";
import { cn } from "@/lib/utils";
import { api, type ApiError } from "@/services/api";
import type { UrlDuplicateCheck } from "@/types/api";

/**
 * Normalize a URL with the competition rules and look it up in the team's own
 * records. Never claims global availability - only the official platform knows.
 */
export function UrlQuickCheck({ className }: { className?: string }) {
  const [url, setUrl] = useState("");
  const [open, setOpen] = useState(false);
  const check = useMutation<UrlDuplicateCheck, ApiError, string>({ mutationFn: api.urls.check });

  function submit(event: FormEvent) {
    event.preventDefault();
    if (!url.trim()) return;
    check.mutate(url.trim(), { onSettled: () => setOpen(true) });
  }

  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverAnchor asChild>
        <form onSubmit={submit} className={cn("relative", className)} role="search">
          <Search className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground" aria-hidden />
          <input
            aria-label="Check URL"
            value={url}
            onChange={(e) => setUrl(e.target.value)}
            placeholder="Check a URL — normalize and find internal duplicates"
            className="h-9 w-full rounded-md border border-input bg-card pr-9 pl-9 text-sm shadow-xs outline-none placeholder:text-muted-foreground focus-visible:border-ring focus-visible:ring-[3px] focus-visible:ring-ring/40"
          />
          {check.isPending && (
            <LoaderCircle className="absolute top-1/2 right-3 size-4 -translate-y-1/2 animate-spin text-muted-foreground" aria-label="Checking" />
          )}
        </form>
      </PopoverAnchor>
      <PopoverContent
        align="start"
        className="w-[min(32rem,calc(100vw-2rem))] p-0"
        onOpenAutoFocus={(e) => e.preventDefault()}
      >
        {check.error && <Message tone="error" title="Check failed" body={check.error.message} />}
        {check.data && <CheckResult result={check.data} />}
      </PopoverContent>
    </Popover>
  );
}

function CheckResult({ result }: { result: UrlDuplicateCheck }) {
  if (!result.valid) {
    return <Message tone="error" title="Not a valid competition URL" body={result.error_message ?? ""} />;
  }
  const matches = result.candidate_matches.length + result.submission_matches.length;
  return (
    <div className="space-y-3 p-4 text-sm">
      <div>
        <p className="text-xs text-muted-foreground">Normalized URL</p>
        <p className="font-mono text-[13px] break-all">{result.normalized}</p>
      </div>
      {result.is_internal_duplicate ? (
        <div className="space-y-2">
          <p className="flex items-center gap-2 font-medium">
            <TriangleAlert className="size-4 text-warning-text" aria-hidden />
            Already in this team's records ({matches})
          </p>
          <ul className="divide-y rounded-md border text-[13px]">
            {result.candidate_matches.map((c) => (
              <li key={c.id} className="flex items-center justify-between gap-3 px-3 py-2">
                <span className="font-mono">{c.id}</span>
                <span className="truncate text-muted-foreground">{c.researcher || "Unassigned"}</span>
                <span className="shrink-0 text-muted-foreground">{c.internal_status}</span>
              </li>
            ))}
            {result.submission_matches.map((s) => (
              <li key={s.id} className="flex items-center justify-between gap-3 px-3 py-2">
                <span className="font-mono">{s.id}</span>
                <span className="truncate text-muted-foreground">{formatDateTime(s.submitted_at)}</span>
                <span className="shrink-0 text-muted-foreground">{s.official_status}</span>
              </li>
            ))}
          </ul>
        </div>
      ) : (
        <p className="flex items-center gap-2 font-medium">
          <CircleCheck className="size-4 text-success-text" aria-hidden />
          Not in this team's records
        </p>
      )}
      <p className="text-xs leading-relaxed text-muted-foreground">{result.note}</p>
    </div>
  );
}

function Message({ tone, title, body }: { tone: "error"; title: string; body: string }) {
  return (
    <div className="flex gap-2.5 p-4 text-sm">
      {tone === "error" && <CircleX className="mt-0.5 size-4 shrink-0 text-destructive" aria-hidden />}
      <div>
        <p className="font-medium">{title}</p>
        <p className="text-muted-foreground">{body}</p>
      </div>
    </div>
  );
}
