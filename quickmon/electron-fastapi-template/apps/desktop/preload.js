const { contextBridge, ipcRenderer } = require("electron");

contextBridge.exposeInMainWorld("quickmonDesktop", {
  getVersion: () => ipcRenderer.invoke("quickmon:get-version"),
  getRuntimePorts: () => ipcRenderer.invoke("quickmon:get-runtime-ports"),
  onStartupProgress: (callback) => {
    const channel = "quickmon:startup-progress";
    ipcRenderer.removeAllListeners(channel);
    ipcRenderer.on(channel, (_event, payload) => {
      callback(payload);
    });
  },
  onStartupError: (callback) => {
    const channel = "quickmon:startup-error";
    ipcRenderer.removeAllListeners(channel);
    ipcRenderer.on(channel, (_event, payload) => {
      callback(payload);
    });
  }
});

