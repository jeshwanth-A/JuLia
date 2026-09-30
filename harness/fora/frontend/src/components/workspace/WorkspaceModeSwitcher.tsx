"use client";

import { useCallback, useEffect, useState } from "react";

import {
  FORGE_RUNTIME_MODE_OPTIONS,
  getForgeRuntimeModeLabel,
  isRuntimeModeSwitcherEnabled,
  setActiveForgeRuntimeMode,
  type ForgeRuntimeMode,
} from "@/lib/forgeRuntimeMode";
import { useForgeRuntimeMode } from "@/hooks/useForgeRuntimeMode";
import { useWorkspaceState, type ShellView } from "./WorkspaceStateContext";

interface WorkspaceModeSwitcherProps {
  /** Chrome = top app tab bar (default). Compact = denser row if needed later. */
  variant?: "chrome" | "compact";
}

type ChromeTabId = "dev" | "publish" | "difference" | "monitor";

function isDocumentFullscreen(): boolean {
  if (typeof document === "undefined") {
    return false;
  }
  return Boolean(document.fullscreenElement);
}

async function enterFullscreen(): Promise<void> {
  if (typeof document === "undefined") {
    return;
  }
  const target =
    (document.querySelector(".app-shell") as HTMLElement | null) ??
    document.documentElement;
  if (!target.requestFullscreen) {
    return;
  }
  await target.requestFullscreen();
}

async function exitFullscreen(): Promise<void> {
  if (typeof document === "undefined" || !document.fullscreenElement) {
    return;
  }
  if (!document.exitFullscreen) {
    return;
  }
  await document.exitFullscreen();
}

/**
 * One ordered chrome strip:
 *   dev → publish → difference → monitor → full screen
 * Views are full-screen pages; full screen is browser fullscreen for the app.
 */
export function WorkspaceModeSwitcher({ variant = "chrome" }: WorkspaceModeSwitcherProps) {
  const mode = useForgeRuntimeMode();
  const {
    state: { shellView },
    setShellView,
  } = useWorkspaceState();
  const switcherEnabled = isRuntimeModeSwitcherEnabled();
  const [isFullscreen, setIsFullscreen] = useState(false);

  useEffect(() => {
    const sync = () => setIsFullscreen(isDocumentFullscreen());
    sync();
    document.addEventListener("fullscreenchange", sync);
    return () => document.removeEventListener("fullscreenchange", sync);
  }, []);

  const toggleFullscreen = useCallback(async () => {
    try {
      if (isDocumentFullscreen()) {
        await exitFullscreen();
      } else {
        await enterFullscreen();
      }
    } catch {
      // User gesture / browser policy can reject fullscreen — stay put.
    }
  }, []);

  const activeTab: ChromeTabId =
    shellView === "difference"
      ? "difference"
      : shellView === "monitor"
        ? "monitor"
        : mode === "publish"
          ? "publish"
          : "dev";

  const selectRuntime = (nextMode: ForgeRuntimeMode) => {
    setActiveForgeRuntimeMode(nextMode);
    setShellView("workspace");
  };

  const selectView = (view: ShellView) => {
    setShellView(view);
  };

  const tabs: Array<{
    id: ChromeTabId;
    label: string;
    title: string;
    onSelect: () => void;
    visible: boolean;
  }> = [
    {
      id: "dev",
      label: "Dev",
      title: getForgeRuntimeModeLabel("dev"),
      onSelect: () => selectRuntime("dev"),
      visible: switcherEnabled,
    },
    {
      id: "publish",
      label: "Fora",
      title: getForgeRuntimeModeLabel("publish"),
      onSelect: () => selectRuntime("publish"),
      visible: switcherEnabled,
    },
    {
      id: "difference",
      label: "difference",
      title: "What Fora includes vs Dev",
      onSelect: () => selectView("difference"),
      visible: true,
    },
    {
      id: "monitor",
      label: "monitor",
      title: "Maintenance metrics and statuses",
      onSelect: () => selectView("monitor"),
      visible: true,
    },
  ];

  const visibleTabs = tabs.filter((tab) => tab.visible);

  return (
    <div
      className={`workspace-runtime-chrome${variant === "compact" ? " workspace-runtime-chrome--compact" : ""}`}
      role="group"
      aria-label="Fora chrome"
    >
      <div className="workspace-runtime-chrome__modes" role="tablist" aria-label="Fora views">
        {visibleTabs.map((tab) => {
          const active = activeTab === tab.id;
          return (
            <button
              key={tab.id}
              role="tab"
              aria-selected={active}
              className={`workspace-runtime-chrome__tab${active ? " workspace-runtime-chrome__tab--active" : ""}`}
              onClick={tab.onSelect}
              title={tab.title}
              type="button"
            >
              {tab.label}
            </button>
          );
        })}
      </div>
      <div className="workspace-runtime-chrome__rest" aria-hidden="true" />
      <button
        aria-pressed={isFullscreen}
        className={`workspace-runtime-chrome__tab workspace-runtime-chrome__fullscreen${isFullscreen ? " workspace-runtime-chrome__tab--active" : ""}`}
        onClick={() => void toggleFullscreen()}
        title={isFullscreen ? "Exit full screen (Esc)" : "Full screen this app"}
        type="button"
      >
        {isFullscreen ? "exit full screen" : "full screen"}
      </button>
    </div>
  );
}
