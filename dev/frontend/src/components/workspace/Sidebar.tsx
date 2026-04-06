"use client";

import { useCallback, type ReactNode } from "react";

import { useForgeAccountProfile } from "@/hooks/useForgeAccountProfile";
import { useWorkspaceState, type SidebarTab } from "./WorkspaceStateContext";
import { ProjectsPanel } from "@/components/workspace/sidebar/ProjectsPanel";
import { SessionsPanel } from "@/components/workspace/sidebar/SessionsPanel";
import { WorkItemsPanel } from "@/components/workspace/sidebar/WorkItemsPanel";

interface SidebarTabDefinition {
  id: SidebarTab;
  label: string;
  icon: ReactNode;
}

interface SidebarProps {
  onCollapse?: () => void;
}

function ProjectsIcon() {
  return (
    <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
      <path d="M3 7h5l2 2h11v9H3V7z" />
    </svg>
  );
}

function SessionsIcon() {
  return (
    <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
      <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" />
    </svg>
  );
}

function WorkItemsIcon() {
  return (
    <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
      <rect x="3" y="3" width="18" height="18" rx="2" />
      <path d="M9 12l2 2 4-4" />
    </svg>
  );
}

function CloseIcon() {
  return (
    <svg aria-hidden="true" viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <path d="M18 6 6 18" />
      <path d="m6 6 12 12" />
    </svg>
  );
}

const TABS: SidebarTabDefinition[] = [
  { id: "projects", label: "Projects", icon: <ProjectsIcon /> },
  { id: "sessions", label: "Sessions", icon: <SessionsIcon /> },
  { id: "work-items", label: "Items", icon: <WorkItemsIcon /> },
];

export function Sidebar({ onCollapse }: SidebarProps) {
  const { profile } = useForgeAccountProfile();
  const {
    state: { sidebarTab },
    setSidebarTab,
  } = useWorkspaceState();

  const handleTabClick = useCallback(
    (tab: SidebarTab) => {
      setSidebarTab(tab);
    },
    [setSidebarTab],
  );

  const title = profile?.card_title || "Forge";

  return (
    <div className="sidebar-shell">
      <div className="workspace-panel-topbar workspace-panel-topbar--sidebar">
        <div className="workspace-panel-topbar__identity">
          <div className="sidebar-brand-mark" aria-hidden>
            F
          </div>
          <div className="sidebar-brand-copy">
            <div className="workspace-panel-topbar__eyebrow">Workspace</div>
            <div className="sidebar-brand-title">{title}</div>
          </div>
        </div>
        {onCollapse ? (
          <button
            aria-label="Collapse workspace sidebar"
            className="workspace-panel-close-btn"
            onClick={onCollapse}
            title="Collapse sidebar"
            type="button"
          >
            <CloseIcon />
          </button>
        ) : null}
      </div>
      <nav className="sidebar-nav" role="tablist" aria-label="Workspace navigation">
        {TABS.map((tab) => (
          <button
            key={tab.id}
            role="tab"
            aria-selected={sidebarTab === tab.id}
            className={`sidebar-nav-btn${sidebarTab === tab.id ? " sidebar-nav-btn--active" : ""}`}
            onClick={() => handleTabClick(tab.id)}
            title={tab.label}
            type="button"
          >
            {tab.icon}
            <span className="sidebar-nav-label">{tab.label}</span>
          </button>
        ))}
      </nav>

      <div className="sidebar-content">
        {sidebarTab === "projects" && <ProjectsPanel />}
        {sidebarTab === "sessions" && <SessionsPanel />}
        {sidebarTab === "work-items" && <WorkItemsPanel />}
      </div>
    </div>
  );
}
