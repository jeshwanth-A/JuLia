import type { Metadata } from "next";

import { WorkspaceShell } from "@/components/workspace/WorkspaceShell";

export const metadata: Metadata = {
  title: "Workspace | JuLia",
  description:
    "JuLia browser workspace for AI-guided execution, collaboration, and production workflows.",
};

export const dynamic = "force-dynamic";

export default function WorkspacePage() {
  return <WorkspaceShell />;
}

