import { useState } from "react";
import type { HealthResponse, NavPage } from "../types/review";
import { Sidebar } from "./Sidebar";
import { TopBar } from "./TopBar";

interface LayoutProps {
  activePage: NavPage;
  onNavigate: (page: NavPage) => void;
  hasActiveReport: boolean;
  health: HealthResponse | null;
  children: React.ReactNode;
}

export function Layout({
  activePage,
  onNavigate,
  hasActiveReport,
  health,
  children,
}: LayoutProps) {
  const [mobileOpen, setMobileOpen] = useState(false);

  return (
    <div className="flex h-screen overflow-hidden bg-canvas">
      <Sidebar
        activePage={activePage}
        onNavigate={onNavigate}
        hasActiveReport={hasActiveReport}
        mobileOpen={mobileOpen}
        onCloseMobile={() => setMobileOpen(false)}
      />

      <div className="flex min-w-0 flex-1 flex-col">
        <TopBar
          activePage={activePage}
          health={health}
          onOpenMobileMenu={() => setMobileOpen(true)}
          onNewReview={() => onNavigate("new-review")}
        />
        <main className="flex-1 overflow-y-auto px-4 py-6 lg:px-8">{children}</main>
      </div>
    </div>
  );
}
