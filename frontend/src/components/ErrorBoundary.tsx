import { CircleX, RotateCcw } from "lucide-react";
import { Component, type ErrorInfo, type ReactNode } from "react";

import { Button } from "@/components/ui/button";

interface State {
  error: Error | null;
}

/**
 * Keeps a rendering bug in one page from blanking the whole app. The layout
 * re-mounts it on navigation (keyed by path), so moving to another page recovers too.
 */
export class ErrorBoundary extends Component<{ children: ReactNode }, State> {
  state: State = { error: null };

  static getDerivedStateFromError(error: Error): State {
    return { error };
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error("IWIT page error", error, info.componentStack);
  }

  render() {
    if (!this.state.error) return this.props.children;
    return (
      <div role="alert" className="mx-auto mt-10 max-w-lg rounded-xl border bg-card p-6 text-center shadow-xs">
        <CircleX className="mx-auto size-8 text-destructive" aria-hidden />
        <h2 className="mt-3 font-semibold">Something went wrong on this page</h2>
        <p className="mt-1 text-sm text-muted-foreground">
          Your data is safe — nothing was saved by this error. Try again, or open another page from the sidebar.
        </p>
        <p className="mt-3 rounded-md bg-muted px-3 py-2 font-mono text-xs break-words text-muted-foreground">{this.state.error.message}</p>
        <Button className="mt-4" variant="outline" onClick={() => this.setState({ error: null })}>
          <RotateCcw aria-hidden /> Try again
        </Button>
      </div>
    );
  }
}
