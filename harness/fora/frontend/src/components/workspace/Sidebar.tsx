"use client";

import { useEffect, useRef } from "react";
import { ProjectsPanel } from "@/components/workspace/sidebar/ProjectsPanel";
import { SessionsPanel } from "@/components/workspace/sidebar/SessionsPanel";

interface SidebarProps {
  onCollapse?: () => void;
}

function CloseIcon() {
  return (
    <svg aria-hidden="true" viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <path d="M18 6 6 18" />
      <path d="m6 6 12 12" />
    </svg>
  );
}

/**
 * Left workspace rail: projects + sessions only.
 * App name is Fora. Forge is the agent (right-rail tab), not the app brand.
 */
export function Sidebar({ onCollapse }: SidebarProps) {
  const shellRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (shellRef.current && shellRef.current.scrollLeft !== 0) {
      shellRef.current.scrollLeft = 0;
    }
  });

  return (
    <div
      ref={shellRef}
      className="sidebar-shell"
      onScroll={(e) => {
        if (e.currentTarget.scrollLeft !== 0) {
          e.currentTarget.scrollLeft = 0;
        }
      }}
    >
      <div className="workspace-panel-topbar workspace-panel-topbar--sidebar">
        <div className="workspace-panel-topbar__identity">
          <div className="sidebar-brand-copy">
            <div className="sidebar-brand-title">Fora</div>
          </div>
        </div>
        {onCollapse ? (
          <button
            aria-label="Collapse workspace sidebar"
            className="workspace-panel-close-btn focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--primary)]"
            onClick={onCollapse}
            title="Collapse sidebar"
            type="button"
          >
            <CloseIcon />
          </button>
        ) : null}
      </div>

      <div
        className="sidebar-content sidebar-content--stacked"
        aria-label="Projects and sessions"
        onScroll={(e) => {
          if (e.currentTarget.scrollLeft !== 0) {
            e.currentTarget.scrollLeft = 0;
          }
        }}
      >
        <section className="sidebar-section sidebar-section--projects" aria-label="Projects">
          <ProjectsPanel />
        </section>
        <section className="sidebar-section sidebar-section--sessions" aria-label="Sessions">
          <SessionsPanel />
        </section>
      </div>
    </div>
  );
}
