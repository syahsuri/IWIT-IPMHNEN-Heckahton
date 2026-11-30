import { CheckCircle2, Database, Loader2, XCircle } from "lucide-react";
import { useEffect, useState } from "react";

import { cn } from "@/lib/utils";
import { api, type HealthResponse } from "@/services/api";

type State =
  | { kind: "loading" }
  | { kind: "ok"; health: HealthResponse }
  | { kind: "error"; message: string };

/**
 * Phase 1 shell: verifies the frontend can reach the backend and that every
 * CSV table exists. Replaced by the dashboard layout in Phase 4.
 */
export default function App() {
  const [state, setState] = useState<State>({ kind: "loading" });

  useEffect(() => {
    api
      .health()
      .then((health) => setState({ kind: "ok", health }))
      .catch((error: Error) => setState({ kind: "error", message: error.message }));
  }, []);

  return (
    <main className="mx-auto flex min-h-screen max-w-xl flex-col justify-center gap-6 p-8">
      <header>
        <p className="text-xs font-semibold tracking-[0.2em] text-primary uppercase">IWIT</p>
        <h1 className="mt-1 text-2xl font-semibold">Illegal Web Intelligence Tracker</h1>
        <p className="mt-1 text-sm text-muted-foreground">Backend connection and storage status</p>
      </header>

      <section className="rounded-lg border bg-card p-5 shadow-sm">
        {state.kind === "loading" && (
          <p className="flex items-center gap-2 text-sm text-muted-foreground">
            <Loader2 className="size-4 animate-spin" /> Contacting backend…
          </p>
        )}
        {state.kind === "error" && (
          <div className="flex items-start gap-2 text-sm text-destructive">
            <XCircle className="mt-0.5 size-4 shrink-0" />
            <div>
              <p className="font-medium">Backend unreachable</p>
              <p className="text-muted-foreground">
                {state.message}. Start it with <code>uvicorn app.main:app --reload</code> in <code>backend/</code>.
              </p>
            </div>
          </div>
        )}
        {state.kind === "ok" && (
          <div className="space-y-4">
            <p className="flex items-center gap-2 text-sm font-medium text-success">
              <CheckCircle2 className="size-4" /> API online · v{state.health.version}
            </p>
            <ul className="grid grid-cols-2 gap-2">
              {Object.entries(state.health.tables).map(([table, exists]) => (
                <li
                  key={table}
                  className={cn(
                    "flex items-center gap-2 rounded-md border px-3 py-2 text-sm",
                    !exists && "border-destructive/40 text-destructive",
                  )}
                >
                  <Database className="size-3.5 text-muted-foreground" />
                  {table}.csv
                </li>
              ))}
            </ul>
          </div>
        )}
      </section>
    </main>
  );
}
