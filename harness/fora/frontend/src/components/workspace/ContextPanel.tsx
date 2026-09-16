"use client";

import { useEffect, useState } from "react";
import { Settings as SettingsIcon } from "lucide-react";

import { FilesPanel } from "./FilesPanel";
import { RunsPanel } from "./RunsPanel";
import { SettingsTab } from "./SettingsTab";
import { SkillsTab } from "./SkillsTab";
import { PluginsTab } from "./PluginsTab";
import { ToolsTab } from "./ToolsTab";
import { useWorkspaceState, type ResourceSubTab } from "./WorkspaceStateContext";

interface ContextPanelProps {
  onCollapse?: () => void;
}

const RESOURCE_TABS: Array<{ id: ResourceSubTab; label: string }> = [
  { id: "files", label: "Files" },
  { id: "programs", label: "Run" },
  { id: "models", label: "Models" },
  { id: "tools", label: "Tools" },
  { id: "plugins", label: "Plugins" },
  { id: "skills", label: "Skills" },
  { id: "agent", label: "Agent" },
];

const TOP_RESOURCE_TABS = RESOURCE_TABS.filter((tab) => tab.id === "models" || tab.id === "agent");
const BOTTOM_RESOURCE_TABS = RESOURCE_TABS.filter((tab) => tab.id === "files" || tab.id === "programs" || tab.id === "tools" || tab.id === "plugins" || tab.id === "skills");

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
  } = useWorkspaceState();
  const [mountedTabs, setMountedTabs] = useState<Record<ResourceSubTab, boolean>>({
    files: resourceSubTab === "files",
    programs: resourceSubTab === "programs",
    models: resourceSubTab === "models",
    "project-hub": false,
    tools: resourceSubTab === "tools",
    plugins: resourceSubTab === "plugins",
    skills: resourceSubTab === "skills",
    agent: resourceSubTab === "agent",
    views: false,
    focus: false,
  });
  useEffect(() => {
    setMountedTabs((current) =>
      current[resourceSubTab] ? current : { ...current, [resourceSubTab]: true },
    );
  }, [resourceSubTab]);

  return (
    <div className="context-tabs-shell" data-active-tab={resourceSubTab}>
      <div className="context-panel-nav-stack">
        <div className="context-panel-launch-row context-panel-launch-row--top">
          {TOP_RESOURCE_TABS.map((tab) => {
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
          <div className="context-panel-utility-grid" aria-label="Workspace utilities">
            <button
              aria-label="Settings"
              className="sidebar-nav-btn context-panel-nav-btn context-panel-nav-btn--utility"
              onClick={() => setSettingsOverlayOpen(true)}
              title="Settings"
              type="button"
            >
              <SettingsIcon aria-hidden="true" strokeWidth={1.9} />
            </button>
          </div>
        </div>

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

        <div className="context-panel-launch-row context-panel-launch-row--bottom">
          {BOTTOM_RESOURCE_TABS.map((tab) => {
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
        {mountedTabs.plugins && (
          <div
            aria-labelledby="context-tab-plugins"
            className="context-tabs-panel"
            hidden={resourceSubTab !== "plugins"}
            id="context-panel-plugins"
            role="tabpanel"
          >
            <PluginsTab />
          </div>
        )}
        {mountedTabs.skills && (
          <div
            aria-labelledby="context-tab-skills"
            className="context-tabs-panel"
            hidden={resourceSubTab !== "skills"}
            id="context-panel-skills"
            role="tabpanel"
          >
            <SkillsTab />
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
            <RunsPanel projectId={currentProjectId} />
          </div>
        )}
        {mountedTabs.models && (
          <div
            aria-labelledby="context-tab-models"
            className="context-tabs-panel"
            hidden={resourceSubTab !== "models"}
            id="context-panel-models"
            role="tabpanel"
          >
            <div className="context-tab-scroll-wrap">
              <SettingsTab surface="models" />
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
              <SettingsTab surface="forge" />
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
