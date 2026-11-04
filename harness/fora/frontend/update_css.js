const fs = require('fs');
const path = require('path');
const file = path.join(__dirname, 'src', 'app', 'globals.css');
let css = fs.readFileSync(file, 'utf8');

function replaceBlock(source, pattern, replacement) {
  const next = source.replace(pattern, replacement);
  if (next === source) throw new Error('pattern not found: ' + pattern);
  return next;
}

css = replaceBlock(css, /\.route-card \{\s+background: color-mix[^}]*transform: translateY\(-1px\);\s+\}/s, `.route-card {
  background: color-mix(in srgb, var(--app-surface) 75%, transparent 25%);
  border: 1px solid var(--app-border);
  border-radius: var(--radius-2xl);
  padding: 24px;
  box-shadow: 0 8px 32px -4px rgba(0, 0, 0, 0.04), inset 0 1px 0 rgba(255, 255, 255, 0.04);
  backdrop-filter: blur(16px);
  -webkit-backdrop-filter: blur(16px);
  transition: all 400ms cubic-bezier(0.16, 1, 0.3, 1);
}

.route-card:hover {
  background: color-mix(in srgb, var(--app-surface) 85%, transparent 15%);
  border-color: color-mix(in srgb, var(--app-accent) 40%, var(--app-border) 60%);
  box-shadow: 0 16px 40px -8px rgba(0, 0, 0, 0.08), inset 0 1px 0 rgba(255, 255, 255, 0.08);
  transform: translateY(-2px);
}`);

css = replaceBlock(css, /\.route-btn--primary \{[^}]*\}\s+\.route-btn--primary:hover:not\(:disabled\) \{[^}]*\}/, `.route-btn--primary {
  background: linear-gradient(135deg, var(--primary), var(--app-accent));
  color: var(--text-on-primary);
  box-shadow: inset 0 1px 1px rgba(255,255,255,0.2), 0 8px 20px -4px rgba(70, 67, 239, 0.3);
  transition: all 300ms cubic-bezier(0.16, 1, 0.3, 1);
}

.route-btn--primary:hover:not(:disabled) {
  box-shadow: inset 0 1px 1px rgba(255,255,255,0.3), 0 12px 28px -4px rgba(70, 67, 239, 0.45);
  filter: brightness(1.05);
}`);

css = replaceBlock(css, /\.route-btn--secondary \{[^}]*\}\s+\.route-btn--secondary:hover:not\(:disabled\) \{[^}]*\}/, `.route-btn--secondary {
  background: color-mix(in srgb, var(--app-surface) 60%, transparent 40%);
  color: var(--app-text);
  border-color: var(--app-border);
  box-shadow: inset 0 1px 0 rgba(255,255,255,0.02), 0 2px 8px -2px rgba(0,0,0,0.04);
}

.route-btn--secondary:hover:not(:disabled) {
  background: var(--app-surface);
  border-color: color-mix(in srgb, var(--app-accent) 30%, var(--app-border) 70%);
  box-shadow: inset 0 1px 0 rgba(255,255,255,0.05), 0 6px 16px -4px rgba(0,0,0,0.06);
}`);

css = replaceBlock(css, /\.route-btn \{[^}]*\}/, `.route-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  border: 1px solid transparent;
  border-radius: var(--radius-md);
  padding: 8px 14px;
  min-height: 38px;
  font-weight: 600;
  font-size: 0.84rem;
  letter-spacing: 0.01em;
  cursor: pointer;
  transition: all 300ms cubic-bezier(0.16, 1, 0.3, 1);
}`);

fs.writeFileSync(file, css);
console.log('CSS modernized successfully');
