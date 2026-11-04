"use client";

import { useEffect, useState, type KeyboardEvent as ReactKeyboardEvent } from "react";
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

  const handleTabKeyDown = (event: ReactKeyboardEvent<HTMLButtonElement>) => {
    if (!["ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key)) {
      return;
    }
    event.preventDefault();
    const currentIndex = RESOURCE_TABS.findIndex((tab) => tab.id === resourceSubTab);
    const nextIndex = event.key === "Home"
      ? 0
      : event.key === "End"
        ? RESOURCE_TABS.length - 1
        : (currentIndex + (event.key === "ArrowRight" ? 1 : -1) + RESOURCE_TABS.length) % RESOURCE_TABS.length;
    const nextTab = RESOURCE_TABS[nextIndex];
    setResourceSubTab(nextTab.id);
    document.getElementById(`context-tab-${nextTab.id}`)?.focus();
  };

  return (
    <div className="context-tabs-shell" data-active-tab={resourceSubTab}>
      <div className="context-panel-nav-stack">
        <div className="context-panel-launch-row context-panel-launch-row--top" role="tablist" aria-label="Workspace views">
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
                onKeyDown={handleTabKeyDown}
                role="tab"
                tabIndex={isActive || (!TOP_RESOURCE_TABS.some((item) => item.id === resourceSubTab) && tab === TOP_RESOURCE_TABS[0]) ? 0 : -1}
                data-tab-id={tab.id}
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
              <span>Collapse</span>
            </button>
          </div>
        ) : null}

        <div className="context-panel-launch-row context-panel-launch-row--bottom" role="tablist" aria-label="Workspace resources">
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
                onKeyDown={handleTabKeyDown}
                role="tab"
                tabIndex={isActive || (!BOTTOM_RESOURCE_TABS.some((item) => item.id === resourceSubTab) && tab === BOTTOM_RESOURCE_TABS[0]) ? 0 : -1}
                data-tab-id={tab.id}
                type="button"
              >
                <span className="sidebar-nav-label">{tab.label}</span>
              </button>
            );
          })}
        </div>
      </div>

      <div className="context-tabs-content">
        <div
          aria-labelledby="context-tab-files"
          className="context-tabs-panel"
          hidden={resourceSubTab !== "files"}
          id="context-panel-files"
          role="tabpanel"
        >
          {(mountedTabs.files || resourceSubTab === "files") && <FilesPanel projectId={currentProjectId} />}
        </div>
        <div
          aria-labelledby="context-tab-tools"
          className="context-tabs-panel"
          hidden={resourceSubTab !== "tools"}
          id="context-panel-tools"
          role="tabpanel"
        >
          {(mountedTabs.tools || resourceSubTab === "tools") && <ToolsTab />}
        </div>
        <div
          aria-labelledby="context-tab-plugins"
          className="context-tabs-panel"
          hidden={resourceSubTab !== "plugins"}
          id="context-panel-plugins"
          role="tabpanel"
        >
          {(mountedTabs.plugins || resourceSubTab === "plugins") && <PluginsTab />}
        </div>
        <div
          aria-labelledby="context-tab-skills"
          className="context-tabs-panel"
          hidden={resourceSubTab !== "skills"}
          id="context-panel-skills"
          role="tabpanel"
        >
          {(mountedTabs.skills || resourceSubTab === "skills") && <SkillsTab />}
        </div>
        <div
          aria-labelledby="context-tab-programs"
          className="context-tabs-panel"
          hidden={resourceSubTab !== "programs"}
          id="context-panel-programs"
          role="tabpanel"
        >
          {(mountedTabs.programs || resourceSubTab === "programs") && <RunsPanel projectId={currentProjectId} />}
        </div>
        <div
          aria-labelledby="context-tab-models"
          className="context-tabs-panel"
          hidden={resourceSubTab !== "models"}
          id="context-panel-models"
          role="tabpanel"
        >
          {(mountedTabs.models || resourceSubTab === "models") && (
            <div className="context-tab-scroll-wrap">
              <SettingsTab surface="models" />
            </div>
          )}
        </div>
        <div
          aria-labelledby="context-tab-agent"
          className="context-tabs-panel"
          hidden={resourceSubTab !== "agent"}
          id="context-panel-agent"
          role="tabpanel"
        >
          {(mountedTabs.agent || resourceSubTab === "agent") && (
            <div className="context-tab-scroll-wrap">
              <SettingsTab surface="forge" />
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
