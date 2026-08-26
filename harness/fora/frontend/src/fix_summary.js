/* eslint-disable @typescript-eslint/no-require-imports */
const fs = require('fs');
let c = fs.readFileSync('components/workspace/SettingsTab.tsx', 'utf8');
c = c.split('<summary className="settings-panel__header" style={{ cursor: "pointer", listStyle: "none" }}>')
     .join('<summary className="settings-panel__header settings-panel__toggle">\n          <span className="settings-panel__toggle-icon" aria-hidden="true">▾</span>');
fs.writeFileSync('components/workspace/SettingsTab.tsx', c);
