import { codeToHtml } from "shiki";

const LANGUAGE_ALIASES: Record<string, string> = {
  js: "javascript",
  jsx: "jsx",
  ts: "typescript",
  py: "python",
  yml: "yaml",
  shell: "bash",
  sh: "bash",
  zsh: "bash",
  md: "markdown",
  text: "txt",
  plaintext: "txt",
};

function escapeHtml(value: string): string {
  return value
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;");
}

export function normalizeCodeLanguage(value: string): string {
  const token = value.trim().toLowerCase();
  if (!token) {
    return "txt";
  }
  return LANGUAGE_ALIASES[token] ?? token;
}

export async function highlightCodeHtml(code: string, language: string): Promise<string> {
  const normalized = normalizeCodeLanguage(language);
  try {
    return await codeToHtml(code, {
      lang: normalized,
      theme: "github-dark",
    });
  } catch {
    return `<pre class="shiki shiki-fallback"><code>${escapeHtml(code)}</code></pre>`;
  }
}

