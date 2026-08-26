import type { Metadata } from "next";

import { RequireForgeName } from "@/components/account/RequireForgeName";
import { WorkspaceShell } from "@/components/workspace/WorkspaceShell";

export const metadata: Metadata = {
  title: "Workspace | Forge",
  description:
    "Forge browser workspace for AI-guided execution, collaboration, and production workflows.",
};

export const dynamic = "force-dynamic";

export default function WorkspacePage() {
  return (
    <RequireForgeName>
      <WorkspaceShell />
    </RequireForgeName>
  );
}
