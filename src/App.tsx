import { useCallback, useEffect, useState } from "react";
import { api } from "./api/client";
import type { HealthResponse, NavPage, ReviewReport, ToastMessage } from "./types/review";
import { Layout } from "./components/Layout";
import { ErrorBoundary } from "./components/ErrorBoundary";
import { ToastContainer } from "./components/Toast";
import { BenchmarkPage } from "./pages/BenchmarkPage";
import { DashboardPage } from "./pages/DashboardPage";
import { HistoryPage } from "./pages/HistoryPage";
import { MultiAgentPage } from "./pages/MultiAgentPage";
import { NewReviewPage } from "./pages/NewReviewPage";
import { RepositoryIntelligencePage } from "./pages/RepositoryIntelligencePage";
import { ReviewResultsPage } from "./pages/ReviewResultsPage";
import { SettingsPage } from "./pages/SettingsPage";
import { ShowcasePage } from "./pages/ShowcasePage";

export default function App() {
  const [activePage, setActivePage] = useState<NavPage>("dashboard");
  const [activeReport, setActiveReport] = useState<ReviewReport | null>(null);
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [toasts, setToasts] = useState<ToastMessage[]>([]);
  const [runningSample, setRunningSample] = useState(false);

  const pushToast = useCallback(
    (type: ToastMessage["type"], title: string, description?: string) => {
      const id = `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
      setToasts((prev) => [...prev, { id, type, title, description }]);
      window.setTimeout(() => {
        setToasts((prev) => prev.filter((t) => t.id !== id));
      }, 4500);
    },
    []
  );

  const dismissToast = useCallback((id: string) => {
    setToasts((prev) => prev.filter((t) => t.id !== id));
  }, []);

  useEffect(() => {
    api
      .health()
      .then((res) => setHealth(res))
      .catch(() => {
        setHealth(null);
      });
  }, []);

  const handleReviewComplete = useCallback(
    (report: ReviewReport) => {
      setActiveReport(report);
      setActivePage("results");
      pushToast(
        "success",
        "Code review completed",
        `${report.project_name}: ${report.total_findings} finding(s) detected`
      );
    },
    [pushToast]
  );

  const handleOpenReview = useCallback(
    async (reviewId: string) => {
      try {
        const report = await api.getReview(reviewId);
        setActiveReport(report);
        setActivePage("results");
      } catch (err) {
        pushToast(
          "error",
          "Could not load review",
          err instanceof Error ? err.message : "Review record unavailable."
        );
      }
    },
    [pushToast]
  );

  const handleRunSample = useCallback(async (useLlm = false) => {
    setRunningSample(true);
    try {
      const report = await api.reviewSample(useLlm);
      handleReviewComplete(report);
    } catch (err) {
      pushToast(
        "error",
        "Sample review failed",
        err instanceof Error ? err.message : "Unable to run sample review."
      );
    } finally {
      setRunningSample(false);
    }
  }, [handleReviewComplete, pushToast]);

  return (
    <Layout
      activePage={activePage}
      onNavigate={setActivePage}
      hasActiveReport={activeReport !== null}
      health={health}
    >
      <ErrorBoundary>
      {activePage === "showcase" && (
        <ShowcasePage
          health={health}
          onNavigate={setActivePage}
          onRunDemo={(useLlm) => void handleRunSample(useLlm)}
          runningSample={runningSample}
        />
      )}

      {activePage === "dashboard" && (
        <DashboardPage
          onNavigate={setActivePage}
          onOpenReview={(id) => void handleOpenReview(id)}
          onRunSample={() => void handleRunSample(false)}
          runningSample={runningSample}
        />
      )}

      {activePage === "new-review" && (
        <NewReviewPage
          health={health}
          onComplete={handleReviewComplete}
          onError={(msg) => pushToast("error", "Review error", msg)}
        />
      )}

      {activePage === "results" && (
        <ReviewResultsPage report={activeReport} onNavigate={setActivePage} />
      )}

      {activePage === "repositories" && (
        <RepositoryIntelligencePage
          onReviewComplete={handleReviewComplete}
          onNotify={pushToast}
        />
      )}

      {activePage === "multi-agent" && <MultiAgentPage onNotify={pushToast} />}

      {activePage === "benchmark" && <BenchmarkPage onNotify={pushToast} />}

      {activePage === "history" && (
        <HistoryPage
          onOpenReview={(id) => void handleOpenReview(id)}
          onNavigate={setActivePage}
          onNotify={pushToast}
        />
      )}

      {activePage === "settings" && <SettingsPage />}
      </ErrorBoundary>

      <ToastContainer toasts={toasts} onDismiss={dismissToast} />
    </Layout>
  );
}
