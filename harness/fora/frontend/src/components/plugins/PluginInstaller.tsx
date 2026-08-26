"use client";

import type { PluginRecord } from "@/lib/api";

interface PluginInstallerProps {
  plugin: PluginRecord;
  pending?: boolean;
  onInstall?: (pluginId: string) => void;
  onUninstall?: (pluginId: string) => void;
}

export function PluginInstaller({ plugin, pending = false, onInstall, onUninstall }: PluginInstallerProps) {
  if (plugin.installed) {
    if (plugin.removable === false || !onUninstall) {
      return (
        <button className="route-btn route-btn--small" disabled type="button">
          Installed
        </button>
      );
    }

    return (
      <button
        className="route-btn route-btn--small route-btn--secondary"
        disabled={pending}
        onClick={() => onUninstall(plugin.id)}
        type="button"
      >
        {pending ? "Uninstalling..." : "Uninstall"}
      </button>
    );
  }

  if (!onInstall) {
    return null;
  }

  return (
    <button
      className="route-btn route-btn--small route-btn--primary"
      disabled={pending}
      onClick={() => onInstall(plugin.id)}
      type="button"
    >
      {pending ? "Installing..." : "Install"}
    </button>
  );
}
