import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MotionConfig } from "framer-motion";
import { LoaderCircle } from "lucide-react";
import { lazy, Suspense, type ReactNode } from "react";
import { BrowserRouter, Route, Routes } from "react-router";

import { TooltipProvider } from "@/components/ui/tooltip";
import AppLayout from "@/layouts/AppLayout";
import { NAV_ITEMS, type NavItem } from "@/lib/navigation";
import CandidateDetailPage from "@/pages/CandidateDetailPage";
import CandidatesPage from "@/pages/CandidatesPage";
import NotFoundPage from "@/pages/NotFoundPage";
import ResearchPage from "@/pages/ResearchPage";
import SectionPage from "@/pages/SectionPage";
import TeamPage from "@/pages/TeamPage";
import { ApiError } from "@/services/api";

// Chart-heavy pages load on demand so the shell renders immediately.
const DashboardPage = lazy(() => import("@/pages/DashboardPage"));

function Page({ children }: { children: ReactNode }) {
  return (
    <Suspense
      fallback={
        <p className="flex items-center gap-2 py-10 text-sm text-muted-foreground">
          <LoaderCircle className="size-4 animate-spin" aria-hidden /> Loading…
        </p>
      }
    >
      {children}
    </Suspense>
  );
}

const PLANNED: Record<string, string[]> = {
  "/submissions": [
    "Record submissions made through the official competition form",
    "Update official statuses (Pending, Valid, Rejected, Duplicate)",
    "Submission chronology and scoring detail",
  ],
  "/reports": [
    "CSV and Excel import of candidates with a preview before saving",
    "CSV and Excel exports of candidates and submissions",
    "Scoring summary and researcher performance reports",
  ],
  "/system": ["Data consistency check", "Backups and restore", "Activity log"],
};

function item(path: string): NavItem {
  return NAV_ITEMS.find((i) => i.to === path)!;
}

export function AppRoutes() {
  return (
    <Routes>
      <Route element={<AppLayout />}>
        <Route
          index
          element={
            <Page>
              <DashboardPage />
            </Page>
          }
        />
        <Route path="candidates" element={<CandidatesPage />} />
        <Route path="candidates/:candidateId" element={<CandidateDetailPage />} />
        <Route path="research" element={<ResearchPage />} />
        <Route path="team" element={<TeamPage />} />
        {Object.entries(PLANNED).map(([path, features]) => (
          <Route key={path} path={path.slice(1)} element={<SectionPage item={item(path)} plannedFeatures={features} />} />
        ))}
        <Route path="*" element={<NotFoundPage />} />
      </Route>
    </Routes>
  );
}

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      // Retry once for network/server hiccups; never for 4xx (not found, validation).
      retry: (count, error) => count < 1 && !(error instanceof ApiError && error.status >= 400 && error.status < 500),
      staleTime: 10_000,
      refetchOnWindowFocus: true,
    },
  },
});

export default function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <MotionConfig reducedMotion="user">
        <TooltipProvider delayDuration={150}>
          <BrowserRouter>
            <AppRoutes />
          </BrowserRouter>
        </TooltipProvider>
      </MotionConfig>
    </QueryClientProvider>
  );
}
