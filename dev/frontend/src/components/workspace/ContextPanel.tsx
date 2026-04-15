"use client";

import { useEffect, useState } from "react";

import { FilesPanel } from "./FilesPanel";
import { ProjectHubTab } from "./ProjectHubTab";
import { ProgramsPanel } from "./ProgramsPanel";
import { SettingsTab } from "./SettingsTab";
import { ToolsTab } from "./ToolsTab";
import { ViewsTab } from "./ViewsTab";
import { useWorkspaceState, type ResourceSubTab } from "./WorkspaceStateContext";

interface ContextPanelProps {
  onCollapse?: () => void;
}

const RESOURCE_TABS: Array<{ id: ResourceSubTab; label: string }> = [
  { id: "files", label: "Files" },
  { id: "programs", label: "Programs" },
  { id: "project-hub", label: "Project Hub" },
  { id: "tools", label: "Tools" },
  { id: "agent", label: "Forge" },
  { id: "views", label: "Views" },
];

function CloseIcon() {
  return (
    <svg aria-hidden="true" viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <path d="M18 6 6 18" />
      <path d="m6 6 12 12" />
    </svg>
  );
}

export function ContextPanel({ onCollapse: _onCollapse }: ContextPanelProps) {
  const {
    state: { currentProjectId, resourceSubTab },
    setResourceSubTab,
    setAboutOverlayOpen,
    setSettingsOverlayOpen,
    setStoreOverlayOpen,
  } = useWorkspaceState();
  const [mountedTabs, setMountedTabs] = useState<Record<ResourceSubTab, boolean>>({
    files: resourceSubTab === "files",
    programs: resourceSubTab === "programs",
    "project-hub": resourceSubTab === "project-hub",
    tools: resourceSubTab === "tools",
    agent: resourceSubTab === "agent",
    views: resourceSubTab === "views",
  });
  useEffect(() => {
    setMountedTabs((current) =>
      current[resourceSubTab] ? current : { ...current, [resourceSubTab]: true },
    );
  }, [resourceSubTab]);

  return (
    <div className="context-tabs-shell" data-active-tab={resourceSubTab}>
      <div className="context-panel-nav-stack">
        <nav className="sidebar-nav context-panel-nav-row" role="tablist" aria-label="Workspace right rail top">
          <div className="context-panel-nav-group context-panel-nav-group--three">
            <button className="sidebar-nav-btn context-panel-nav-btn" onClick={() => setStoreOverlayOpen(true)} type="button">
              <span className="sidebar-nav-label">Store</span>
            </button>
            <button className="sidebar-nav-btn context-panel-nav-btn" onClick={() => setSettingsOverlayOpen(true)} type="button">
              <span className="sidebar-nav-label">Settings</span>
            </button>
            <button className="sidebar-nav-btn context-panel-nav-btn" onClick={() => setAboutOverlayOpen(true)} type="button">
              <span className="sidebar-nav-label">About</span>
            </button>
          </div>
        </nav>

        {_onCollapse ? (
          <div style={{ padding: "0 14px 10px", display: "flex", justifyContent: "center" }}>
            <button
              aria-label="Collapse context panel"
              className="route-btn route-btn--secondary route-btn--small"
              onClick={_onCollapse}
              title="Collapse context"
              type="button"
            >
              <CloseIcon />
              <span>Close</span>
            </button>
          </div>
        ) : null}

        <nav className="sidebar-nav context-panel-nav-row" role="tablist" aria-label="Workspace right rail middle">
          <div className="context-panel-nav-group context-panel-nav-group--three">
            {RESOURCE_TABS.slice(3, 6).map((tab) => {
              const isActive = resourceSubTab === tab.id;
              return (
                <button
                  key={tab.id}
                  aria-controls={`context-panel-${tab.id}`}
                  aria-selected={isActive}
                  className={`sidebar-nav-btn context-panel-nav-btn${isActive ? " sidebar-nav-btn--active" : ""}`}
                  id={`context-tab-${tab.id}`}
                  onClick={() => setResourceSubTab(tab.id)}
                  role="tab"
                  tabIndex={isActive ? 0 : -1}
                  type="button"
                >
                  <span className="sidebar-nav-label">{tab.label}</span>
                </button>
              );
            })}
          </div>
        </nav>

        <nav className="sidebar-nav context-panel-nav-row context-panel-nav-row--last" role="tablist" aria-label="Workspace right rail bottom">
          <div className="context-panel-nav-group context-panel-nav-group--three">
            {RESOURCE_TABS.slice(0, 3).map((tab) => {
              const isActive = resourceSubTab === tab.id;
              return (
                <button
                  key={tab.id}
                  aria-controls={`context-panel-${tab.id}`}
                  aria-selected={isActive}
                  className={`sidebar-nav-btn context-panel-nav-btn${isActive ? " sidebar-nav-btn--active" : ""}`}
                  id={`context-tab-${tab.id}`}
                  onClick={() => setResourceSubTab(tab.id)}
                  role="tab"
                  tabIndex={isActive ? 0 : -1}
                  type="button"
                >
                  <span className="sidebar-nav-label">{tab.label}</span>
                </button>
              );
            })}
          </div>
        </nav>
      </div>

      <div className="context-tabs-content">
        {mountedTabs.files && (
          <div
            aria-labelledby="context-tab-files"
            className="context-tabs-panel"
            hidden={resourceSubTab !== "files"}
            id="context-panel-files"
            role="tabpanel"
          >
            <FilesPanel projectId={currentProjectId} />
          </div>
        )}
        {mountedTabs.tools && (
          <div
            aria-labelledby="context-tab-tools"
            className="context-tabs-panel"
            hidden={resourceSubTab !== "tools"}
            id="context-panel-tools"
            role="tabpanel"
          >
            <ToolsTab />
          </div>
        )}
        {mountedTabs.programs && (
          <div
            aria-labelledby="context-tab-programs"
            className="context-tabs-panel"
            hidden={resourceSubTab !== "programs"}
            id="context-panel-programs"
            role="tabpanel"
          >
            <ProgramsPanel projectId={currentProjectId} />
          </div>
        )}
        {mountedTabs["project-hub"] && (
          <div
            aria-labelledby="context-tab-project-hub"
            className="context-tabs-panel"
            hidden={resourceSubTab !== "project-hub"}
            id="context-panel-project-hub"
            role="tabpanel"
          >
            <div className="context-tab-scroll-wrap">
              <ProjectHubTab />
            </div>
          </div>
        )}
        {mountedTabs.agent && (
          <div
            aria-labelledby="context-tab-agent"
            className="context-tabs-panel"
            hidden={resourceSubTab !== "agent"}
            id="context-panel-agent"
            role="tabpanel"
          >
            <div className="context-tab-scroll-wrap">
              <SettingsTab />
            </div>
          </div>
        )}
        {mountedTabs.views && (
          <div
            aria-labelledby="context-tab-views"
            className="context-tabs-panel"
            hidden={resourceSubTab !== "views"}
            id="context-panel-views"
            role="tabpanel"
          >
            <div className="context-tab-scroll-wrap">
              <ViewsTab />
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
