import { createMemo, createResource, createSignal } from "solid-js"
import { TextAttributes } from "@opentui/core"
import { useProject } from "../context/project"
import { DialogSelect, type DialogSelectOption } from "../ui/dialog-select"
import { useDialog } from "../ui/dialog"
import { useTheme } from "../context/theme"
import { useToast } from "../ui/toast"
import {
  formatToolsInventory,
  listWorkspaceTools,
  loadCrudState,
  toolsRoot,
  type WorkspaceToolEntry,
} from "../../../opencode/src/workspace-tools/store"
import { useClipboard } from "../context/clipboard"

function worktreePath(project: ReturnType<typeof useProject>) {
  return project.data.instance.path.worktree || project.data.instance.path.directory || project.data.project.worktree || ""
}

function Status(props: { enabled: boolean }) {
  const { theme } = useTheme()
  if (props.enabled) {
    return (
      <span style={{ fg: theme.success, attributes: TextAttributes.BOLD }}>enabled</span>
    )
  }
  return <span style={{ fg: theme.textMuted }}>disabled</span>
}

export function DialogWorkspaceTools() {
  const project = useProject()
  const toast = useToast()
  const clipboard = useClipboard()
  const { theme } = useTheme()
  const [tick, setTick] = createSignal(0)

  const worktree = createMemo(() => worktreePath(project))

  const [state] = createResource(
    () => ({ wt: worktree(), n: tick() }),
    async ({ wt }) => {
      if (!wt) return { tools: [] as WorkspaceToolEntry[], crud: false, root: "" }
      const [tools, crud] = await Promise.all([listWorkspaceTools(wt), loadCrudState(wt)])
      return { tools, crud: crud.enabled, root: toolsRoot(wt) }
    },
  )

  const options = createMemo((): DialogSelectOption<string>[] => {
    const data = state()
    const head: DialogSelectOption<string>[] = [
      {
        value: "__refresh__",
        title: "Refresh list",
        description: "Reload tools/ from disk",
      },
    ]
    if (!data) return head
    if (data.tools.length === 0) {
      return [
        ...head,
        {
          value: "__empty__",
          title: "(no workspace tools)",
          description: "Drop tools/*.ts or use /crud-tools then register_tool",
          disabled: true,
        },
      ]
    }
    return [
      ...head,
      ...data.tools.map((t) => ({
        value: t.id,
        title: t.id,
        description: t.description ?? t.file,
        footer: <Status enabled={t.enabled} />,
      })),
    ]
  })

  const titleView = createMemo(() => {
    const data = state()
    const crud = data?.crud ? "CRUD ON" : "CRUD OFF"
    const root = data?.root ? data.root : "tools/"
    return (
      <box flexDirection="column">
        <text attributes={TextAttributes.BOLD}>Workspace tools</text>
        <text fg={theme.textMuted}>
          {root} · {crud} · defaults stay available
        </text>
      </box>
    )
  })

  return (
    <DialogSelect
      title="Workspace tools"
      titleView={titleView()}
      options={options()}
      footerHints={[
        { title: "builtins", label: "always on", side: "left" },
        { title: "CRUD", label: "/crud-tools", side: "right" },
      ]}
      onSelect={async (option) => {
        if (option.value === "__empty__") return
        if (option.value === "__refresh__") {
          setTick((n) => n + 1)
          toast.show({ variant: "info", message: "Tools list refreshed", duration: 1500 })
          return
        }
        const wt = worktree()
        if (wt) {
          try {
            const text = await formatToolsInventory(wt)
            await clipboard.write?.(text)
          } catch {
            // ignore clipboard failures
          }
        }
        toast.show({
          variant: "info",
          message: `Workspace tool: ${option.value}`,
          duration: 2000,
        })
        // Keep open for browsing; Esc closes
      }}
    />
  )
}
