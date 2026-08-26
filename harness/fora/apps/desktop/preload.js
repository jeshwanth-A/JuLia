/**
 * Forge Desktop — Electron preload script.
 *
 * Exposes a minimal IPC bridge to the renderer (splash.html and the
 * Next.js frontend running in the BrowserWindow).  nodeIntegration is
 * disabled and contextIsolation is enabled, so all renderer↔main
 * communication goes through this bridge.
 */

const { contextBridge, ipcRenderer } = require("electron");

contextBridge.exposeInMainWorld("forgeDesktop", {
  /** Returns the Electron app version string (from package.json). */
  getVersion: () => ipcRenderer.invoke("forge:get-version"),

  /** Returns the current auto-update status object (Phase 9). */
  getUpdateStatus: () => ipcRenderer.invoke("forge:get-update-status"),

  /** Open the native folder picker and return the selected absolute path. */
  selectDirectory: () => ipcRenderer.invoke("forge:select-directory"),

  /**
   * Register a callback that fires whenever the main process sends a
   * startup-progress update.  The callback receives an object:
   *   { stage: string, message: string, progress: number }
   * where progress is 0–100.
   */
  onStartupProgress: (callback) => {
    ipcRenderer.on("forge:startup-progress", (_event, data) => {
      callback(data);
    });
  },

  /**
   * Register a callback that fires when the main process reports a
   * fatal startup error.  The callback receives { message: string }.
   */
  onStartupError: (callback) => {
    ipcRenderer.on("forge:startup-error", (_event, data) => {
      callback(data);
    });
  },
});
