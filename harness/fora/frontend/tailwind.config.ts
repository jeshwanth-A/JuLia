import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        base: "var(--bg-base)",
        context: "var(--bg-context)",
        primary: "var(--primary)",
        accent: "var(--accent)",
        "text-primary": "var(--text-primary)",
        "text-muted": "var(--text-muted)",
        danger: "var(--danger)",
        success: "var(--success)",
        warning: "var(--warning)",
        // Fora workspace design tokens (src/styles/tokens.css, dark + light via html[data-theme]).
        "fx-bg": "var(--fx-bg)",
        "fx-surface": "var(--fx-surface)",
        "fx-surface-2": "var(--fx-surface-2)",
        "fx-border": "var(--fx-border)",
        "fx-text": "var(--fx-text)",
        "fx-muted": "var(--fx-text-muted)",
        "fx-accent": "var(--fx-accent)",
        "fx-danger": "var(--fx-danger)",
        "fx-success": "var(--fx-success)",
        "fx-warning": "var(--fx-warning)",
      },
      fontSize: {
        "fx-xs": "var(--fx-text-xs)",
        "fx-sm": "var(--fx-text-sm)",
        "fx-md": "var(--fx-text-md)",
        "fx-lg": "var(--fx-text-lg)",
      },
      spacing: {
        "fx-1": "var(--fx-space-1)",
        "fx-2": "var(--fx-space-2)",
        "fx-3": "var(--fx-space-3)",
        "fx-4": "var(--fx-space-4)",
        "fx-5": "var(--fx-space-5)",
        "fx-6": "var(--fx-space-6)",
      },
      boxShadow: {
        soft: "var(--shadow-soft)",
        float: "var(--shadow-float)",
        glow: "var(--shadow-glow)",
      },
      borderRadius: {
        none: "0",
        sm: "4px",
        DEFAULT: "6px",
        md: "6px",
        lg: "8px",
        xl: "12px",
        "2xl": "16px",
        "3xl": "20px",
        full: "999px",
        "fx-sm": "var(--fx-radius-sm)",
        "fx-md": "var(--fx-radius-md)",
        "fx-lg": "var(--fx-radius-lg)",
      },
      fontFamily: {
        display: ["var(--font-display)", "Space Grotesk", "sans-serif"],
        "fx-ui": ["var(--fx-font-ui)", "sans-serif"],
        "fx-content": ["var(--fx-font-content)", "monospace"],
        "fx-code": ["var(--fx-font-code)", "monospace"],
        body: ["var(--font-body)", "Cerebri Sans", "Inter", "sans-serif"],
        mono: ["var(--font-mono)", "JetBrains Mono", "monospace"],
      },
    },
  },
};

export default config;
