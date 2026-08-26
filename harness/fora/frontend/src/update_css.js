/* eslint-disable @typescript-eslint/no-require-imports */
const fs = require('fs');
const file = 'c:/Users/jeshw/Downloads/dev/Forge/dev/frontend/src/app/globals.css';
let content = fs.readFileSync(file, 'utf8');

content = content.replace(/\.sidebar-edge-toggle \{[\s\S]*?\.sidebar-edge-toggle--open \{[\s\S]*?\}/, `.sidebar-edge-toggle {
  position: absolute;
  top: 24px;
  z-index: 50;
  width: 28px;
  height: 28px;
  border: 1px solid var(--app-border-subtle);
  border-radius: 999px;
  background: color-mix(in srgb, var(--app-surface) 90%, transparent);
  backdrop-filter: blur(12px);
  -webkit-backdrop-filter: blur(12px);
  color: var(--app-text-muted);
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  box-shadow: 0 4px 12px rgba(0,0,0,0.08);
  transition: all 200ms cubic-bezier(0.16, 1, 0.3, 1);
}

.sidebar-edge-toggle:hover {
  background: var(--app-surface);
  color: var(--app-accent);
  box-shadow: 0 6px 16px rgba(0,0,0,0.12);
  transform: scale(1.08);
}

.sidebar-edge-toggle svg {
  width: 14px;
  height: 14px;
  flex-shrink: 0;
}

.sidebar-edge-toggle--open {
  border-radius: 999px;
}`);

content = content.replace(/\.panel-float-toggle \{[\s\S]*?\.panel-float-toggle--right \{[\s\S]*?\}/, `.panel-float-toggle {
  position: absolute;
  top: 24px;
  z-index: 50;
  display: none;
  width: 28px;
  height: 28px;
  border: 1px solid var(--app-border-subtle);
  background: color-mix(in srgb, var(--app-surface) 90%, transparent);
  backdrop-filter: blur(12px);
  -webkit-backdrop-filter: blur(12px);
  color: var(--app-text-muted);
  align-items: center;
  justify-content: center;
  cursor: pointer;
  transition: all 200ms cubic-bezier(0.16, 1, 0.3, 1);
  box-shadow: 0 4px 12px rgba(0,0,0,0.08);
  border-radius: 999px;
}

.panel-float-toggle--visible {
  display: flex;
}

.panel-float-toggle:hover {
  color: var(--app-accent);
  background: var(--app-surface);
  box-shadow: 0 6px 16px rgba(0,0,0,0.12);
  transform: scale(1.08);
}

.panel-float-toggle svg {
  width: 14px;
  height: 14px;
}

.panel-float-toggle--left {
  left: 24px;
}

.panel-float-toggle--right {
  right: 24px;
}`);

content = content.replace(/\.query-commands \{[\s\S]*?\.query-shell \{[\s\S]*?transition: max-height 220ms ease;\n\}/, `.query-commands {
  position: absolute;
  bottom: calc(100% + 12px);
  left: 0;
  width: 100%;
  max-width: 500px;
  max-height: 320px;
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding: 8px;
  background: color-mix(in srgb, var(--app-surface) 85%, transparent);
  backdrop-filter: blur(16px);
  -webkit-backdrop-filter: blur(16px);
  border: 1px solid var(--app-border);
  border-radius: var(--radius-xl);
  box-shadow: 0 12px 32px rgba(0, 0, 0, 0.12);
  z-index: 100;
}

.query-shell {
  position: relative;
  display: grid;
  gap: 8px;
  max-height: 320px;
  transition: max-height 220ms ease;
}`);

content = content.replace(/\.query-cmd-chip \{[\s\S]*?\.query-cmd-chip__meta \{[\s\S]*?\n\}/, `.query-cmd-chip {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 12px;
  border-radius: var(--radius-md);
  border: none;
  background: transparent;
  color: var(--app-text);
  font-size: 0.9rem;
  text-align: left;
  cursor: pointer;
  transition: background 150ms ease;
  width: 100%;
}

.query-cmd-chip:hover,
.query-cmd-chip--active {
  background: color-mix(in srgb, var(--app-accent) 15%, var(--app-surface-muted) 85%);
}

.query-cmd-chip__badge {
  font-family: var(--font-mono), monospace;
  font-size: 0.75rem;
  background: color-mix(in srgb, var(--app-accent) 10%, transparent);
  color: var(--app-accent);
  padding: 2px 6px;
  border-radius: 4px;
  font-weight: 600;
}

.query-cmd-chip__meta {
  margin-left: auto;
  color: var(--app-text-muted);
  font-size: 0.8rem;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  max-width: 40%;
}`);

fs.writeFileSync(file, content);
console.log('Update successful');
