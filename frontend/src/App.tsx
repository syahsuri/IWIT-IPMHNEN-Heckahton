import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MotionConfig } from "framer-motion";
import { lazy } from "react";
import { BrowserRouter, Route, Routes } from "react-router";

import { TooltipProvider } from "@/components/ui/tooltip";
import AppLayout from "@/layouts/AppLayout";
import NotFoundPage from "@/pages/NotFoundPage";
import { ApiError } from "@/services/api";

// Every page loads on demand (the layout provides the Suspense fallback), so the
// shell appears immediately and each workspace only downloads its own code.
const DashboardPage = lazy(() => import("@/pages/DashboardPage"));
const DiscoveryPage = lazy(() => import("@/pages/DiscoveryPage"));
const CandidatesPage = lazy(() => import("@/pages/CandidatesPage"));
const CandidateImportPage = lazy(() => import("@/pages/CandidateImportPage"));
const CandidateDetailPage = lazy(() => import("@/pages/CandidateDetailPage"));
const CasesPage = lazy(() => import("@/pages/CasesPage"));
const CaseDetailPage = lazy(() => import("@/pages/CaseDetailPage"));
const ReportsPage = lazy(() => import("@/pages/ReportsPage"));
const ResearchPage = lazy(() => import("@/pages/ResearchPage"));
const SubmissionsPage = lazy(() => import("@/pages/SubmissionsPage"));
const SystemPage = lazy(() => import("@/pages/SystemPage"));
const TeamPage = lazy(() => import("@/pages/TeamPage"));

export function AppRoutes() {
  return (
    <Routes>
      <Route element={<AppLayout />}>
        <Route index element={<DashboardPage />} />
        <Route path="candidates" element={<CandidatesPage />} />
        <Route path="candidates/import" element={<CandidateImportPage />} />
        <Route path="candidates/:candidateId" element={<CandidateDetailPage />} />
        <Route path="cases" element={<CasesPage />} />
        <Route path="cases/:caseId" element={<CaseDetailPage />} />
        <Route path="discovery" element={<DiscoveryPage />} />
        <Route path="reports" element={<ReportsPage />} />
        <Route path="research" element={<ResearchPage />} />
        <Route path="submissions" element={<SubmissionsPage />} />
        <Route path="system" element={<SystemPage />} />
        <Route path="team" element={<TeamPage />} />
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
