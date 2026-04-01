"use client";

import { useCallback, useEffect, useMemo, useState } from "react";

import { useOpenCodeContext } from "@/hooks/OpenCodeProvider";
import { getSettings } from "@/lib/api";

import { SETTINGS_CHANGED_EVENT, type SettingsChangedDetail } from "./WorkspaceEventContexts";

export interface WorkspaceHelpDetails {
  model: string;
  modelLabel: string;
  queryMode: string;
  executionMode: string;
  thinkingDisplay: string;
  showThinking: boolean;
  showToolDetails: boolean;
  showGovernedProgress: boolean;
  showFollowUpPrompt: boolean;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function getAtPath(source: unknown, path: string): unknown {
  const parts = path.split(".").filter(Boolean);
  let current: unknown = source;
  for (const part of parts) {
    if (!isRecord(current)) {
      return undefined;
    }
    current = current[part];
  }
  return current;
}

function formatModelLabel(modelToken: string): string {
  const normalized = modelToken.trim();
  if (!normalized) {
    return "Not selected";
  }
  const parts = normalized.split("/").filter(Boolean);
  if (parts.length <= 1) {
    return normalized;
  }
  return `${parts.slice(1).join(" /")} (${parts[0]})`;
}

function formatQueryModeLabel(queryMode: string): string {
  switch (queryMode) {
    case "user_choose":
      return "I choose";
    case "agent_choose":
    default:
      return "JuLia chooses";
  }
}

function formatExecutionModeLabel(executionMode: string): string {
  switch (executionMode) {
    case "local_files":
      return "Local Tools";
    case "ai_tool_live_creation":
      return "AI Live Tool Gen";
    case "dynamic_both":
    default:
      return "Both";
  }
}

function toWorkspaceHelpDetails(settings: unknown, model: string): WorkspaceHelpDetails {
  const queryMode = String(getAtPath(settings, "plugin.loop.query_mode") ?? "agent_choose").trim().toLowerCase();
  const executionMode = String(getAtPath(settings, "plugin.tools.execution_mode") ?? "dynamic_both").trim().toLowerCase();
  const thinkingDisplay = String(getAtPath(settings, "plugin.loop.thinking_display") ?? "collapsible").trim().toLowerCase();

  return {
    model,
    modelLabel: formatModelLabel(model),
    queryMode: formatQueryModeLabel(queryMode),
    executionMode: formatExecutionModeLabel(executionMode),
    thinkingDisplay,
    showThinking: getAtPath(settings, "plugin.loop.show_thinking") === true,
    showToolDetails: getAtPath(settings, "plugin.loop.show_tool_details") === true,
    showGovernedProgress: getAtPath(settings, "plugin.loop.show_governed_progress") === true,
    showFollowUpPrompt: getAtPath(settings, "plugin.loop.show_followup_prompt") !== false,
  };
}

export function useWorkspaceHelpDetails(): WorkspaceHelpDetails {
  const {
    state: { currentModel },
  } = useOpenCodeContext();
  const [settings, setSettings] = useState<unknown>(null);

  const applySettings = useCallback((value: unknown) => {
    setSettings(value);
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    void getSettings(controller.signal)
      .then((payload) => {
        if (!controller.signal.aborted) {
          applySettings(payload);
        }
      })
      .catch(() => {});

    const handleSettingsChanged = (event: Event) => {
      const detail = (event as CustomEvent<SettingsChangedDetail>).detail;
      if (detail?.settings) {
        applySettings(detail.settings);
      }
    };

    window.addEventListener(SETTINGS_CHANGED_EVENT, handleSettingsChanged as EventListener);
    return () => {
      controller.abort();
      window.removeEventListener(SETTINGS_CHANGED_EVENT, handleSettingsChanged as EventListener);
    };
  }, [applySettings]);

  return useMemo(() => toWorkspaceHelpDetails(settings, currentModel || ""), [currentModel, settings]);
}
