"use client";

import { useCallback, useEffect, useMemo, useState } from "react";

import { runAgentTool, type RuntimeFileRecord } from "@/lib/api";
import { toast } from "@/lib/toast";

import { useRuntimeFiles } from "@/hooks/useRuntimeFiles";
import { useWorkspaceState } from "./WorkspaceStateContext";

const RUNNABLE_EXTENSIONS = [".bat", ".cmd", ".py", ".js", ".mjs", ".cjs", ".sh"];

function normalizeLocation(value: string): string {
  return String(value || "").trim().replace(/\/+/g, "/");
}

function fileNameForRecord(file: RuntimeFileRecord): string {
  const normalized = normalizeLocation(file.location);
  const parts = normalized.split("/").filter(Boolean);
  return parts[parts.length - 1] || file.title || file.file_id;
}

function extensionForRecord(file: RuntimeFileRecord): string {
  const filename = fileNameForRecord(file).toLowerCase();
  const match = filename.match(/(\.[a-z0-9]+)$/i);
  return match ? match[1] : "";
}

function isRunnableProgram(file: RuntimeFileRecord): boolean {
  return RUNNABLE_EXTENSIONS.includes(extensionForRecord(file));
}

function directoryForRecord(file: RuntimeFileRecord): string {
  const normalized = normalizeLocation(file.location);
  const parts = normalized.split("/").filter(Boolean);
  if (parts.length <= 1) {
    return ".";
  }
  return parts.slice(0, -1).join("/");
}

function buildProgramCommand(file: RuntimeFileRecord): { code: string; language: "shell" } {
  const extension = extensionForRecord(file);
  const normalizedPath = normalizeLocation(file.location).replace(/\//g, "\\").replace(/"/g, '\\"');
  if (extension === ".py") {
    return { code: `python "${normalizedPath}"`, language: "shell" };
  }
  if (extension === ".js" || extension === ".mjs" || extension === ".cjs") {
    return { code: `node "${normalizedPath}"`, language: "shell" };
  }
  if (extension === ".bat" || extension === ".cmd") {
    return { code: `call "${normalizedPath}"`, language: "shell" };
  }
  return { code: `sh "${normalizedPath}"`, language: "shell" };
}

function summarizeProgramResult(result: unknown): string {
  if (typeof result !== "object" || result === null) {
    return "Program finished.";
  }
  const record = result as Record<string, unknown>;
  const exitCode = typeof record.exit_code === "number" ? record.exit_code : Number.NaN;
  const stdout = String(record.stdout ?? "").trim();
  const stderr = String(record.stderr ?? "").trim();
  if (Number.isFinite(exitCode) && exitCode !== 0) {
    return stderr || `Program exited with code ${exitCode}.`;
  }
  return stdout || stderr || "Program finished.";
}

export function ProgramsPanel({ projectId }: { projectId?: string | null }) {
  const { files, loading, error, refreshFiles } = useRuntimeFiles(projectId);
  const {
    state: { interactionProgramRequest },
    setInteractionProgramRequest,
  } = useWorkspaceState();
  const [runningFileId, setRunningFileId] = useState<string | null>(null);
  const [lastResultByFileId, setLastResultByFileId] = useState<Record<string, string>>({});

  const runnableFiles = useMemo(
    () => files.filter(isRunnableProgram).sort((left, right) => right.updated_at.localeCompare(left.updated_at)),
    [files],
  );

  const handleRun = useCallback(async (file: RuntimeFileRecord) => {
    const fileId = String(file.file_id || "").trim();
    if (!fileId) {
      return;
    }
    setRunningFileId(fileId);
    try {
      const command = buildProgramCommand(file);
      const response = await runAgentTool("run_script", {
        ...command,
        timeout_seconds: 300,
        allowed_paths: [directoryForRecord(file)],
      });
      const summary = summarizeProgramResult(response?.result);
      setLastResultByFileId((current) => ({ ...current, [fileId]: summary }));
      toast.success(`${fileNameForRecord(file)} ran successfully.`);
    } catch (cause) {
      const message = cause instanceof Error ? cause.message : "Failed to run program.";
      setLastResultByFileId((current) => ({ ...current, [fileId]: message }));
      toast.error(message);
    } finally {
      setRunningFileId(null);
    }
  }, []);

  useEffect(() => {
    if (!interactionProgramRequest || runnableFiles.length === 0) {
      return;
    }
    const targetPath = normalizeLocation(interactionProgramRequest.path || "");
    const targetProgramId = String(interactionProgramRequest.programId || "").trim();
    const matchedFile = runnableFiles.find((file) => {
      const filePath = normalizeLocation(file.location || "");
      const fileId = String(file.file_id || "").trim();
      return (targetPath && filePath === targetPath) || (targetProgramId && fileId === targetProgramId);
    });
    if (!matchedFile) {
      return;
    }
    void handleRun(matchedFile);
    setInteractionProgramRequest((current) =>
      current?.requestId === interactionProgramRequest.requestId ? null : current,
    );
  }, [handleRun, interactionProgramRequest, runnableFiles, setInteractionProgramRequest]);

  return (
    <div className="context-tab-scroll-wrap">
      <div className="flex items-center justify-between gap-2 px-3 py-2 border-b border-app-border-subtle">
        <div>
          <div className="text-sm font-semibold text-app-text">Programs</div>
          <div className="text-xs text-app-text-muted">Click a runnable file to execute it with Forge&apos;s runtime tools.</div>
        </div>
        <button
          className="context-toolbar__button context-toolbar__button--action"
          onClick={() => void refreshFiles()}
          type="button"
        >
          Refresh
        </button>
      </div>

      {!projectId ? (
        <div className="px-3 py-4 text-sm text-app-text-muted">Open a project to browse runnable programs.</div>
      ) : loading ? (
        <div className="px-3 py-4 text-sm text-app-text-muted">Loading programs...</div>
      ) : error ? (
        <div className="px-3 py-4 text-sm text-[var(--app-error)]">{error.message}</div>
      ) : runnableFiles.length === 0 ? (
        <div className="px-3 py-4 text-sm text-app-text-muted">No runnable `.bat`, `.cmd`, `.py`, `.js`, or `.sh` files were found yet.</div>
      ) : (
        <div className="flex flex-col gap-2 p-3">
          {runnableFiles.map((file) => {
            const fileId = String(file.file_id || "");
            const isRunning = runningFileId === fileId;
            const filename = fileNameForRecord(file);
            const result = lastResultByFileId[fileId];
            return (
              <button
                key={fileId}
                className="text-left rounded-lg border border-app-border bg-app-surface p-3 hover:bg-app-surface-hover transition-colors"
                disabled={isRunning}
                onClick={() => void handleRun(file)}
                title="Click to run"
                type="button"
              >
                <div className="flex items-start justify-between gap-3">
                  <div className="min-w-0">
                    <div className="text-sm font-medium text-app-text truncate">{filename}</div>
                    <div className="text-xs text-app-text-muted truncate">{file.location}</div>
                    <div className="mt-1 text-[11px] uppercase tracking-wide text-app-text-muted">{extensionForRecord(file).replace(".", "") || "program"}</div>
                  </div>
                  <div className="shrink-0">
                    <span className="context-toolbar__button context-toolbar__button--action">
                      {isRunning ? "Running..." : "Run"}
                    </span>
                  </div>
                </div>
                {result ? (
                  <div className="mt-2 text-xs text-app-text-muted whitespace-pre-wrap break-words">{result}</div>
                ) : null}
              </button>
            );
          })}
        </div>
      )}
    </div>
  );
}
