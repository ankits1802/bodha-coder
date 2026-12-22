"use client";

import { useRef, useState, type KeyboardEvent, type ReactNode } from "react";
import { useSession } from "@/lib/session/useSession";
import { PlanBanner } from "../plan-banner/PlanBanner";
import { useShortcuts } from "../shortcuts/useShortcuts";
import { SHARED_TEXT } from "../strings";
import { TourHost } from "../tour/TourHost";
import { DropOverlay } from "../upload-drop/DropOverlay";
import { PhoneBar } from "./PhoneBar";
import { Sidebar } from "./Sidebar";
import { useSidebarCollapsed } from "./useSidebarCollapsed";

const SIDEBAR_ID = "app-sidebar";
const OPEN_MENU =
  "max-lg:fixed max-lg:top-15 max-lg:bottom-0 max-lg:left-0 max-lg:z-30 max-lg:w-72 max-lg:max-w-[85vw] max-lg:overflow-y-auto max-lg:overscroll-contain max-lg:pb-home max-lg:shadow-dialog";

export function AppShell({ children }: { children: ReactNode }) {
  const { user } = useSession();
  const [menuOpen, setMenuOpen] = useState(false);
  const menuButton = useRef<HTMLButtonElement>(null);
  const sidebar = useSidebarCollapsed();
  useShortcuts("global", { toggleSidebar: sidebar.toggle });
  if (!user) return null;
  const collapsed = sidebar.collapsed && !menuOpen;

  function onKeyDown(event: KeyboardEvent): void {
    if (event.key !== "Escape" || !menuOpen || event.defaultPrevented) return;
    setMenuOpen(false);
    menuButton.current?.focus();
  }

  return (
    <div className="flex min-h-screen flex-col lg:flex-row" onKeyDown={onKeyDown}>
      <a
        href="#main"
        className="sr-only rounded-control bg-surface px-3 py-2 focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-50"
      >
        {SHARED_TEXT.skipToContent}
      </a>
      <PhoneBar user={user} menuId={SIDEBAR_ID} open={menuOpen} buttonRef={menuButton} onToggle={() => setMenuOpen((open) => !open)} />
      <div
        id={SIDEBAR_ID}
        className={`${menuOpen ? OPEN_MENU : "hidden"} lg:sticky lg:top-0 lg:block lg:h-dvh lg:flex-none lg:overflow-x-hidden lg:overflow-y-auto lg:transition-[width] lg:duration-200 motion-reduce:transition-none ${collapsed ? "lg:w-16" : "lg:w-58"}`}
      >
        <Sidebar user={user} collapsed={collapsed} onToggle={sidebar.toggle} onNavigate={() => setMenuOpen(false)} />
      </div>
      {menuOpen ? <div aria-hidden="true" onClick={() => setMenuOpen(false)} className="fixed inset-0 top-15 z-20 bg-scrim lg:hidden" /> : null}
      <main id="main" tabIndex={-1} inert={menuOpen} className="min-w-0 flex-1 px-4 pt-8 pb-12 outline-none sm:px-8 lg:px-12 lg:pt-10">
        <div className="flex w-full flex-col gap-6">
          <PlanBanner user={user} />
          {children}
        </div>
      </main>
      <TourHost user={user} onMenu={setMenuOpen} />
      <DropOverlay user={user} />
    </div>
  );
}
