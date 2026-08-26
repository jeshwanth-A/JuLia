"use client";

import { useEffect, useState } from "react";

import { highlightCodeHtml } from "@/lib/syntax";

interface HighlightedCodeProps {
  code: string;
  language?: string;
  className?: string;
}

export function HighlightedCode({ code, language = "txt", className }: HighlightedCodeProps) {
  const [html, setHtml] = useState("<pre class=\"shiki\"><code></code></pre>");

  useEffect(() => {
    let cancelled = false;
    void highlightCodeHtml(code, language).then((nextHtml) => {
      if (!cancelled) {
        setHtml(nextHtml);
      }
    });
    return () => {
      cancelled = true;
    };
  }, [code, language]);

  return <div className={className} dangerouslySetInnerHTML={{ __html: html }} />;
}

