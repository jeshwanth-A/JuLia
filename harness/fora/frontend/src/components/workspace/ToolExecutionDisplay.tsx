"use client";

import type { Part } from "@/types/opencode";
import { ToolPartCard } from "./ToolPartCard";

interface ToolExecutionDisplayProps {
  part: Extract<Part, { type: "tool" }>;
}

export function ToolExecutionDisplay({ part }: ToolExecutionDisplayProps) {
  return <ToolPartCard part={part} />;
}
