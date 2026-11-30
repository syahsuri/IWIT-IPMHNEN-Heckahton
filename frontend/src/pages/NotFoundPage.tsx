import { Link } from "react-router";

import { Button } from "@/components/ui/button";

export default function NotFoundPage() {
  return (
    <div className="grid min-h-[50vh] place-items-center text-center">
      <div>
        <p className="text-sm font-medium text-primary">404</p>
        <h1 className="mt-1 text-2xl font-semibold tracking-tight">Page not found</h1>
        <p className="mt-2 text-sm text-muted-foreground">That address does not match any IWIT workspace.</p>
        <Button asChild className="mt-5" size="sm">
          <Link to="/">Back to dashboard</Link>
        </Button>
      </div>
    </div>
  );
}
