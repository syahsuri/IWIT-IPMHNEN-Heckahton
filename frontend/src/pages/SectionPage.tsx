import { Construction } from "lucide-react";

import { PageHeader } from "@/components/PageHeader";
import type { NavItem } from "@/lib/navigation";

/**
 * Interim screen for workspaces scheduled in later build phases. It states
 * plainly what is not built yet instead of showing sample data.
 */
export default function SectionPage({ item, plannedFeatures }: { item: NavItem; plannedFeatures: string[] }) {
  return (
    <>
      <PageHeader title={item.label} description={item.description} />
      <section className="rounded-xl border border-dashed bg-card p-6">
        <div className="flex items-start gap-3">
          <Construction className="mt-0.5 size-5 text-muted-foreground" aria-hidden />
          <div>
            <h2 className="font-medium">This workspace is still being built</h2>
            <p className="mt-1 text-sm text-muted-foreground">
              The backend API for it is already live (see the API docs at{" "}
              <a className="text-primary underline-offset-4 hover:underline" href="http://127.0.0.1:8000/docs" target="_blank" rel="noreferrer">
                127.0.0.1:8000/docs
              </a>
              ). The screen will provide:
            </p>
            <ul className="mt-3 list-disc space-y-1 pl-5 text-sm text-muted-foreground">
              {plannedFeatures.map((feature) => (
                <li key={feature}>{feature}</li>
              ))}
            </ul>
          </div>
        </div>
      </section>
    </>
  );
}
