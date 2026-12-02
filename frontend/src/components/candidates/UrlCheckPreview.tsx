import { CircleCheck, CircleX, LoaderCircle, TriangleAlert } from "lucide-react";
import { Link } from "react-router";

import { useUrlCheck } from "@/hooks/queries";

/**
 * Live result of the competition normalization rules for a URL being typed,
 * plus matches in the team's own records. Internal scope only.
 */
export function UrlCheckPreview({ url, excludeId }: { url: string; excludeId?: string }) {
  const { data, isFetching, isError } = useUrlCheck(url);
  if (!url.trim()) return null;

  const matches = (data?.candidate_matches ?? []).filter((m) => m.id !== excludeId);
  const submissions = data?.submission_matches ?? [];
  const related = (data?.related_matches ?? []).filter((r) => r.id !== excludeId);

  return (
    <div role="status" aria-live="polite" className="rounded-md border bg-muted/40 px-3 py-2 text-xs">
      {isFetching && !data && (
        <p className="flex items-center gap-1.5 text-muted-foreground">
          <LoaderCircle className="size-3.5 animate-spin" aria-hidden /> Checking URL…
        </p>
      )}
      {isError && <p className="text-muted-foreground">Could not check the URL right now.</p>}
      {data && !data.valid && (
        <p className="flex items-start gap-1.5 text-destructive">
          <CircleX className="mt-px size-3.5 shrink-0" aria-hidden />
          {data.error_message}
        </p>
      )}
      {data?.valid && (
        <div className="space-y-1.5">
          <p className="flex flex-wrap items-baseline gap-x-2">
            <span className="text-muted-foreground">Normalized</span>
            <span className="font-mono text-[13px] text-foreground">{data.normalized}</span>
          </p>
          {matches.length > 0 ? (
            <div className="flex items-start gap-1.5 text-warning-text">
              <TriangleAlert className="mt-px size-3.5 shrink-0" aria-hidden />
              <span>
                Already recorded internally as{" "}
                {matches.map((m, i) => (
                  <span key={m.id}>
                    {i > 0 && ", "}
                    <Link to={`/candidates/${m.id}`} className="font-mono underline underline-offset-2" target="_blank" rel="noreferrer">
                      {m.id}
                    </Link>
                  </span>
                ))}
                {submissions.length > 0 && ` · submitted ${submissions.length}×`}
              </span>
            </div>
          ) : (
            <p className="flex items-center gap-1.5 text-success-text">
              <CircleCheck className="size-3.5" aria-hidden /> Not in this team's records
              {submissions.length > 0 && ` (but submitted ${submissions.length}×)`}
            </p>
          )}
          {related.length > 0 && (
            <div className="flex items-start gap-1.5 text-warning-text">
              <TriangleAlert className="mt-px size-3.5 shrink-0" aria-hidden />
              <span>
                Variant of a site the team already has:{" "}
                {related.slice(0, 3).map((r, i) => (
                  <span key={r.kind + r.id}>
                    {i > 0 && ", "}
                    <span className="font-mono">{r.normalized_url}</span> (
                    {r.relation === "path_variant" ? "other path" : "other subdomain"}, {r.kind === "submission" ? `submitted · ${r.status}` : r.id})
                  </span>
                ))}
                {related.length > 3 && ` +${related.length - 3} more`}. Counted as a different link, but the organizers may reject
                a mere variant.
              </span>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
