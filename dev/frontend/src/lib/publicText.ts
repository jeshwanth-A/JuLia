const HIDDEN_BLOCK_PATTERNS = [
  /<system-reminder>[\s\S]*?<\/system-reminder>/gi,
  /<internal-planner>[\s\S]*?<\/internal-planner>/gi,
];

const FORBIDDEN_INLINE_PATTERNS = [
  /<system-reminder>/gi,
  /<\/system-reminder>/gi,
  /SYSTEM REMINDER:/gi,
  /<internal-planner>/gi,
  /<\/internal-planner>/gi,
  /^\s*PLAN MODE:.*$/gim,
  /^\s*\[(?:SYSTEM NOTE|INTERNAL)\].*$/gim,
];

const INTERNAL_TRACE_LINE_PATTERNS = [
  /^\s*Called the [\w .-]+ tool with the following input:.*$/gim,
];

const WHITESPACE_RE = /[ \t]+/g;
const BLANK_LINE_RE = /\n{3,}/g;

export function sanitizeVisibleText(value: unknown): string {
  let cleaned = String(value ?? "");

  for (const pattern of HIDDEN_BLOCK_PATTERNS) {
    cleaned = cleaned.replace(pattern, "");
  }
  for (const pattern of FORBIDDEN_INLINE_PATTERNS) {
    cleaned = cleaned.replace(pattern, "");
  }
  for (const pattern of INTERNAL_TRACE_LINE_PATTERNS) {
    cleaned = cleaned.replace(pattern, "");
  }

  cleaned = cleaned.replace(/\r\n/g, "\n").replace(/\r/g, "\n");
  cleaned = cleaned
    .split("\n")
    .map((line) => line.replace(WHITESPACE_RE, " ").trimEnd())
    .join("\n");
  cleaned = cleaned.replace(BLANK_LINE_RE, "\n\n");
  return cleaned.trim();
}

export function sanitizeVisibleValue(value: unknown): unknown {
  if (typeof value === "string") {
    return sanitizeVisibleText(value);
  }
  if (Array.isArray(value)) {
    return value.map((item) => sanitizeVisibleValue(item));
  }
  if (value && typeof value === "object") {
    return Object.fromEntries(
      Object.entries(value).map(([key, entry]) => [key, sanitizeVisibleValue(entry)]),
    );
  }
  return value;
}

export function isHiddenSyntheticTextPart(part: {
  type?: unknown;
  synthetic?: unknown;
  text?: unknown;
}): boolean {
  if (part.type !== "text" || part.synthetic !== true) {
    return false;
  }
  return sanitizeVisibleText(part.text).length === 0;
}
