/* eslint-disable @typescript-eslint/no-require-imports */
const fs = require('fs');
const file = 'c:/Users/jeshw/Downloads/dev/Forge/dev/frontend/src/components/workspace/WorkspaceShell.tsx';
let content = fs.readFileSync(file, 'utf8');

content = content.replace(
  'import { SettingsOverlay } from "./SettingsOverlay";\nimport { StoreOverlay } from "./StoreOverlay";',
  'import { SettingsTab } from "./SettingsTab";\nimport { StoreTab } from "./StoreTab";'
);

content = content.replace(
  '      sidebarOpen,\n      currentProjectId,\n    },\n    setModels,',
  '      sidebarOpen,\n      currentProjectId,\n      settingsOverlayOpen,\n      storeOverlayOpen,\n    },\n    setModels,'
);

content = content.replace(
  '    setSidebarOpen,\n    applyOptimistic,',
  '    setSidebarOpen,\n    setSettingsOverlayOpen,\n    setStoreOverlayOpen,\n    applyOptimistic,'
);

content = content.replace(
  '          <div className="workspace-side__content">\n            <ErrorBoundary fallbackDescription="Chat panel crashed while rendering.">\n              <AgentChatPanel />\n            </ErrorBoundary>\n          </div>',
  `          <div className="workspace-side__content">
            <ErrorBoundary fallbackDescription="Central panel crashed while rendering.">
              {settingsOverlayOpen ? (
                <div style={{ display: 'flex', flexDirection: 'column', height: '100%', background: 'var(--app-surface)', position: 'absolute', inset: 0, zIndex: 10 }}>
                  <div style={{ padding: '16px 24px', borderBottom: '1px solid var(--app-border-subtle)', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                    <h2 style={{ margin: 0, fontSize: '1.25rem', fontFamily: 'var(--font-display, inherit)' }}>Settings</h2>
                    <button onClick={() => setSettingsOverlayOpen(false)} style={{ border: '1px solid var(--app-border)', background: 'var(--app-surface-muted)', padding: '6px 14px', borderRadius: 0, cursor: 'pointer', fontSize: '0.85rem', color: 'var(--app-text)', fontWeight: 600 }}>Close</button>
                  </div>
                  <div style={{ flex: 1, overflow: 'auto' }}>
                    <SettingsTab />
                  </div>
                </div>
              ) : storeOverlayOpen ? (
                <div style={{ display: 'flex', flexDirection: 'column', height: '100%', background: 'var(--app-surface)', position: 'absolute', inset: 0, zIndex: 10 }}>
                  <div style={{ padding: '16px 24px', borderBottom: '1px solid var(--app-border-subtle)', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                    <h2 style={{ margin: 0, fontSize: '1.25rem', fontFamily: 'var(--font-display, inherit)' }}>Store</h2>
                    <button onClick={() => setStoreOverlayOpen(false)} style={{ border: '1px solid var(--app-border)', background: 'var(--app-surface-muted)', padding: '6px 14px', borderRadius: 0, cursor: 'pointer', fontSize: '0.85rem', color: 'var(--app-text)', fontWeight: 600 }}>Close</button>
                  </div>
                  <div style={{ flex: 1, overflow: 'auto' }}>
                    <StoreTab />
                  </div>
                </div>
              ) : (
                <AgentChatPanel />
              )}
            </ErrorBoundary>
          </div>`
);

content = content.replace(
  '      {/* Overlay drawers for Settings and Store */}\n      <SettingsOverlay />\n      <StoreOverlay />\n      <ActionLogsOverlay />',
  '      {/* Settings/Store now in central view */}\n      <ActionLogsOverlay />'
);

fs.writeFileSync(file, content);
console.log('Done updating WorkspaceShell');
