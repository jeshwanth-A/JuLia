# JuLia Design System

This document captures the current token and primitive layer used by the web app (`dev/frontend`).

## 1) Token layers

### Base design tokens (`src/styles/tokens.css`)

| Category | Tokens |
| --- | --- |
| Backgrounds | `--bg-base`, `--bg-context` |
| Brand | `--primary`, `--accent` |
| Text | `--text-primary`, `--text-muted`, `--text-on-primary` |
| Status | `--danger`, `--success`, `--warning` |
| Shadow | `--shadow-soft`, `--shadow-float`, `--shadow-glow` |
| Radius | `--radius-sm`, `--radius-md`, `--radius-lg`, `--radius-xl`, `--radius-2xl` |
| Typography | `--font-display`, `--font-body`, `--font-mono` |

### Semantic app tokens (`src/app/globals.css`)

Semantic tokens map base values to UI intent:
- `--app-bg`
- `--app-surface`
- `--app-surface-muted`
- `--app-border`
- `--app-border-subtle`
- `--app-text`
- `--app-text-muted`
- `--app-error`
- `--app-success`
- `--app-warning`

Dark mode overrides are applied via `:root[data-theme="dark"]`.

### Tailwind aliases (`tailwind.config.ts`)

Tailwind extends map directly to token variables:

- Colors: `base`, `context`, `primary`, `accent`, `text-primary`, `text-muted`, `danger`, `success`, `warning`
- Shadows: `soft`, `float`, `glow`
- Radius: `sm`, `md`, `lg`, `xl`, `2xl`
- Fonts: `display`, `body`, `mono`

## 2) Primitive component catalog

Location: `dev/frontend/src/components/ui`

| Primitive | Purpose | Key props |
| --- | --- | --- |
| `Button` | Primary and secondary actions | `tone: primary/secondary/ghost/danger` |
| `Input` | Text and numeric input controls | `invalid`, native input props |
| `Badge` | Inline state/status chip | `tone: neutral/info/success/warning/danger` |
| `Card` | Content grouping container | native `div` attributes |
| `Panel` | Section-level container | `label` for aria labeling |
| `Avatar` | User/model identity display | `src`, `alt`, `name`, `size` |
| `Dropdown` | Keyboard-accessible single select | `options`, `value`, `onValueChange` |
| `Modal` | Accessible dialog overlay | `open`, `title`, `description`, `onClose` |
| `Tooltip` | Hover/focus helper content | `content`, `side`, `align` |

## 3) Usage examples

```tsx
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { Input } from "@/components/ui/Input";

export function ExamplePanel() {
  return (
    <Card style={{ display: "grid", gap: 12 }}>
      <Badge tone="info">Draft</Badge>
      <Input placeholder="Project name" />
      <Button tone="primary">Save project</Button>
    </Card>
  );
}
```

## 4) Accessibility conventions

The current primitives include built-in accessibility behavior:

- **Modal**: focus trap, escape-to-close, `aria-modal`, title/description wiring.
- **Dropdown**: keyboard navigation (`ArrowUp`, `ArrowDown`, `Home`, `End`, `Enter`, `Escape`) and ARIA listbox roles.
- **Tooltip**: focus + hover activation with `role="tooltip"`.
- **Button/Input**: normalized `aria-disabled` and `aria-invalid` handling.

When adding new primitives:
1. Use semantic roles/labels by default.
2. Prefer token variables over hard-coded color values.
3. Keep variants explicit (`tone`, `size`, `state`) instead of ad-hoc class names.

## 5) Extension notes

- Prefer adding new values to `tokens.css` first, then map into semantic/tailwind aliases.
- Keep project-facing naming as `JuLia` in labels, docs, and user-visible copy.
- For visual regression guardrails, add component tests under `dev/frontend` test setup when introducing new primitive behavior.

