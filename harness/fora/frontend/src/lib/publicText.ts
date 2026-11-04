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

function stripHiddenBlocks(value: string): string {
  const tagPattern = /<(\/)?(system-reminder|internal-planner)>/gi;
  const stack: string[] = [];
  let cleaned = "";
  let cursor = 0;
  let match: RegExpExecArray | null;

  while ((match = tagPattern.exec(value)) !== null) {
    if (stack.length === 0) {
      cleaned += value.slice(cursor, match.index);
    }
    const tag = match[2].toLowerCase();
    if (match[1]) {
      const openIndex = stack.lastIndexOf(tag);
      if (openIndex >= 0) {
        stack.length = openIndex;
      }
    } else {
      stack.push(tag);
    }
    cursor = tagPattern.lastIndex;
  }

  if (stack.length === 0) {
    cleaned += value.slice(cursor);
  }
  return cleaned;
}

export function sanitizeVisibleText(value: unknown): string {
  let cleaned = stripHiddenBlocks(String(value ?? ""));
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

function sanitizeValue(value: unknown, ancestors: WeakSet<object>): unknown {
  if (typeof value === "string") {
    return sanitizeVisibleText(value);
  }
  if (value && typeof value === "object") {
    if (ancestors.has(value)) {
      return "[Circular]";
    }
    ancestors.add(value);
    try {
      if (Array.isArray(value)) {
        return value.map((item) => sanitizeValue(item, ancestors));
      }
      return Object.fromEntries(
        Object.entries(value).map(([key, entry]) => [key, sanitizeValue(entry, ancestors)]),
      );
    } finally {
      ancestors.delete(value);
    }
  }
  return value;
}

export function sanitizeVisibleValue(value: unknown): unknown {
  return sanitizeValue(value, new WeakSet());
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

/** TTS reads shorter than the chat surface; keep a sentence-boundary limit. */
export const SPOKEN_TEXT_MAX_CHARS = 2000;

/**
 * Reduce a full Markdown reply to something worth hearing: drop fenced code,
 * tables, link syntax, headings, and tool/path noise, then collapse whitespace.
 * Used only as a fallback when the model did not send a `speech` digest.
 */
export function stripForSpeech(value: unknown): string {
  let cleaned = sanitizeVisibleText(value);
  if (!cleaned) {
    return "";
  }
  cleaned = cleaned
    .replace(/```[\s\S]*?```/g, " ")
    .replace(/~~~[\s\S]*?~~~/g, " ")
    .replace(/`([^`]*)`/g, "$1");

  // Replace common math operators and arrows with readable speech
  cleaned = cleaned
    .replace(/\\(?:longrightarrow|rightarrow|to|implies)/g, " -> ")
    .replace(/\\(?:longleftarrow|leftarrow)/g, " <- ")
    .replace(/\\(?:pm|mp)/g, " plus or minus ")
    .replace(/\\times/g, " times ")
    .replace(/\\div/g, " divided by ")
    .replace(/\\neq/g, " not equal to ")
    .replace(/\\leq/g, " less than or equal to ")
    .replace(/\\geq/g, " greater than or equal to ")
    .replace(/\\approx/g, " approximately ");

  // Unwrap LaTeX text/math commands (\text{...}, \textbf{...}, \frac{a}{b}, etc.)
  let prev = "";
  do {
    prev = cleaned;
    cleaned = cleaned.replace(
      /\\(?:text(?:bf|it|sf|tt|rm|normal|sc|sl)?|mathrm|mathbf|mathit|mathsf|mathtt|operatorname)\{([^{}]*)\}/g,
      "$1",
    );
  } while (cleaned !== prev);

  cleaned = cleaned
    .replace(/\\frac\{([^{}]*)\}\{([^{}]*)\}/g, "$1 / $2")
    .replace(/\\sqrt\{([^{}]*)\}/g, "square root of $1");

  // Unescape standard escaped LaTeX characters
  cleaned = cleaned.replace(/\\[&%_#$]/g, (m) => m[1]);
  // Remove remaining backslash command words
  cleaned = cleaned.replace(/\\[a-zA-Z]+/g, " ");

  // Remove math block delimiters
  cleaned = cleaned
    .replace(/\$\$([\s\S]*?)\$\$/g, " $1 ")
    .replace(/\\\[([\s\S]*?)\\\]/g, " $1 ")
    .replace(/\\\(([\s\S]*?)\\\)/g, " $1 ")
    .replace(/(?<!\$)\$([^\$\n]+?)\$(?!\$)/g, " $1 ");

  // Markdown tables: drop separator rows and flatten remaining cells.
  cleaned = cleaned
    .split("\n")
    .filter((line) => !/^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$/.test(line))
    .map((line) =>
      /^\s*\|.*\|\s*$/.test(line)
        ? line
            .trim()
            .replace(/^\|/, "")
            .replace(/\|$/, "")
            .split("|")
            .map((cell) => cell.trim())
            .filter(Boolean)
            .join(", ")
        : line,
    )
    .join("\n");
  cleaned = cleaned
    .replace(/^\s{0,3}#{1,6}\s*/gm, "")
    .replace(/^\s{0,3}>\s?/gm, "")
    .replace(/^\s{0,3}[-*+]\s+/gm, "")
    .replace(/^\s{0,3}\d+[.)]\s+/gm, "")
    .replace(/!\[[^\]]*\]\([^)]*\)/g, " ")
    .replace(/\[([^\]]+)\]\([^)]*\)/g, "$1")
    .replace(/\*\*([^*]+)\*\*/g, "$1")
    .replace(/__([^_]+)__/g, "$1")
    .replace(/\*([^*]+)\*/g, "$1")
    .replace(/(^|\s)_([^_\s][^_]*?)_(?=\s|$)/gm, "$1$2")
    .replace(/(^|\s)~~([^~\n]+)~~(?=\s|$)/gm, "$1$2")
    .replace(/https?:\/\/\S+/g, " ")
    .replace(/[ \t]+/g, " ")
    .replace(/\n{2,}/g, " ")
    .trim();
  return cleaned;
}

/**
 * Choose the text to speak: the model's `speech` digest when present, else a
 * stripped version of the full reply. Cuts at a sentence boundary if long.
 */
export function resolveSpokenText(
  speech: unknown,
  fallbackText: unknown,
  limit: number = SPOKEN_TEXT_MAX_CHARS,
): string {
  const digest = sanitizeVisibleText(speech).replace(/\s+/g, " ").trim();
  const source = digest || stripForSpeech(fallbackText);
  if (source.length <= limit) {
    return source;
  }
  let window = source.slice(0, limit);
  if (/[\uD800-\uDBFF]$/.test(window)) {
    window = window.slice(0, -1);
  }
  const cut = Math.max(
    window.lastIndexOf(". "),
    window.lastIndexOf("! "),
    window.lastIndexOf("? "),
  );
  return (cut >= limit / 2 ? window.slice(0, cut + 1) : window).trim();
}
