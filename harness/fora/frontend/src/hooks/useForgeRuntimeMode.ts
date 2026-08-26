"use client";

import { useEffect, useState } from "react";

import {
  FORGEFORA_SELF_DEV_CHANGED_EVENT,
  FORGE_RUNTIME_MODE_CHANGED_EVENT,
  getActiveForgeRuntimeMode,
  isForgeforaSelfDevEnabled,
  type ForgeRuntimeMode,
} from "@/lib/forgeRuntimeMode";

export function useForgeRuntimeMode(): ForgeRuntimeMode {
  const [mode, setMode] = useState<ForgeRuntimeMode>(() => getActiveForgeRuntimeMode());

  useEffect(() => {
    const refresh = () => setMode(getActiveForgeRuntimeMode());
    refresh();
    window.addEventListener(FORGE_RUNTIME_MODE_CHANGED_EVENT, refresh);
    window.addEventListener("storage", refresh);
    return () => {
      window.removeEventListener(FORGE_RUNTIME_MODE_CHANGED_EVENT, refresh);
      window.removeEventListener("storage", refresh);
    };
  }, []);

  return mode;
}

export function useForgeforaSelfDevEnabled(): boolean {
  const [enabled, setEnabled] = useState<boolean>(() => isForgeforaSelfDevEnabled());

  useEffect(() => {
    const refresh = () => setEnabled(isForgeforaSelfDevEnabled());
    refresh();
    window.addEventListener(FORGEFORA_SELF_DEV_CHANGED_EVENT, refresh);
    window.addEventListener("storage", refresh);
    return () => {
      window.removeEventListener(FORGEFORA_SELF_DEV_CHANGED_EVENT, refresh);
      window.removeEventListener("storage", refresh);
    };
  }, []);

  return enabled;
}
