import { useHealth } from "@/hooks/queries";
import { cn } from "@/lib/utils";

/** Connection indicator. State is spelled out - the dot never carries meaning alone. */
export function BackendStatus() {
  const { data, isError, isPending } = useHealth();
  const state = isPending ? "connecting" : isError ? "offline" : "online";
  const label = {
    connecting: "Connecting to API…",
    offline: "API offline",
    online: `API online · v${data?.version ?? ""}`,
  }[state];

  return (
    <p className="flex items-center gap-2 text-xs text-muted-foreground" role="status">
      <span
        aria-hidden
        className={cn(
          "size-2 rounded-full",
          state === "online" && "bg-outcome-valid",
          state === "offline" && "bg-outcome-rejected",
          state === "connecting" && "animate-pulse bg-muted-foreground/50",
        )}
      />
      {label}
    </p>
  );
}
