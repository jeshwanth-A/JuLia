"use client";

import { useEffect, useState } from "react";

import { FilesPanel } from "./FilesPanel";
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
  { id: "tools", label: "Tools" },
  { id: "agent", label: "Agent" },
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
    setSettingsOverlayOpen,
    setStoreOverlayOpen,
  } = useWorkspaceState();
  const [mountedTabs, setMountedTabs] = useState<Record<ResourceSubTab, boolean>>({
    files: resourceSubTab === "files",
    programs: resourceSubTab === "programs",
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
      <div className="context-toolbar">
        <div className="context-toolbar__tabs" role="tablist" aria-label="Workspace right rail tabs">
          {RESOURCE_TABS.map((tab) => {
            const isActive = resourceSubTab === tab.id;
            return (
              <button
                key={tab.id}
                aria-controls={`context-panel-${tab.id}`}
                aria-selected={isActive}
                className={`context-toolbar__button${isActive ? " context-toolbar__button--active" : ""}`}
                id={`context-tab-${tab.id}`}
                onClick={() => setResourceSubTab(tab.id)}
                role="tab"
                tabIndex={isActive ? 0 : -1}
                type="button"
              >
                {tab.label}
              </button>
            );
          })}
        </div>
        <button className="context-toolbar__button context-toolbar__button--action" onClick={() => setSettingsOverlayOpen(true)} type="button">
          Settings
        </button>
        <button className="context-toolbar__button context-toolbar__button--action" onClick={() => setStoreOverlayOpen(true)} type="button">
          Store
        </button>
        {_onCollapse ? (
          <button
            aria-label="Collapse context panel"
            className="workspace-panel-close-btn workspace-panel-close-btn--context"
            onClick={_onCollapse}
            title="Collapse context"
            type="button"
          >
            <CloseIcon />
          </button>
        ) : null}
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
