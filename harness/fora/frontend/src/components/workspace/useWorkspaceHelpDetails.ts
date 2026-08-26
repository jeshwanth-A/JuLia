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
  showTokenUsage: boolean;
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
    case "i_choose":
    case "user_choose":
      return "I Choose";
    case "forge_chooses":
    case "forge_choose":
    default:
      return "Forge Chooses";
  }
}

function formatCapabilitySelectionLabel(value: unknown): string {
  if (Array.isArray(value)) {
    const labels = value
      .map((item) => String(item ?? "").trim().toLowerCase())
      .filter(Boolean)
      .map((token) => {
        if (token === "create_tools") return "Create Tools";
        if (token === "use_store") return "Use Store";
        return token === "use_existing_tools" ? "Use Existing Tools" : "";
      })
      .filter(Boolean);
    return labels.length > 0 ? labels.join(", ") : "No tool capabilities";
  }
  const executionMode = String(value ?? "").trim().toLowerCase();
  if (!executionMode) {
    return "No tool capabilities";
  }
  if (executionMode === "local_files") {
    return "Use Existing Tools";
  }
  return "Use Existing Tools, Create Tools";
}

function toWorkspaceHelpDetails(settings: unknown, model: string): WorkspaceHelpDetails {
  const queryMode = String(
    getAtPath(settings, "plugin.loop.control_policy") ??
      getAtPath(settings, "plugin.loop.query_mode") ??
      "forge_chooses",
  ).trim().toLowerCase();
  const capabilitySelection =
    getAtPath(settings, "plugin.tools.capability_selection") ??
    getAtPath(settings, "plugin.tools.execution_mode") ??
    ["use_existing_tools", "create_tools"];
  const thinkingDisplay = String(getAtPath(settings, "plugin.loop.thinking_display") ?? "collapsible").trim().toLowerCase();

  return {
    model,
    modelLabel: formatModelLabel(model),
    queryMode: formatQueryModeLabel(queryMode),
    executionMode: formatCapabilitySelectionLabel(capabilitySelection),
    thinkingDisplay,
    showThinking: getAtPath(settings, "plugin.loop.show_thinking") === true,
    showToolDetails: getAtPath(settings, "plugin.loop.show_tool_details") === true,
    showGovernedProgress: getAtPath(settings, "plugin.loop.show_governed_progress") === true,
    showFollowUpPrompt: getAtPath(settings, "plugin.loop.show_followup_prompt") !== false,
    showTokenUsage: getAtPath(settings, "plugin.loop.show_token_usage") !== false,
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
