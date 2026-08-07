import { createMemo, createResource, createSignal } from "solid-js"
import { TextAttributes } from "@opentui/core"
import { useProject } from "../context/project"
import { DialogSelect, type DialogSelectOption } from "../ui/dialog-select"
import { useDialog } from "../ui/dialog"
import { useTheme } from "../context/theme"
import { useToast } from "../ui/toast"
import { loadCrudState, toolsRoot } from "../../../opencode/src/workspace-tools/store"
import { notifyForgeCrudChanged, writeForgeCrudEnabled } from "../util/forge-status"

function worktreePath(project: ReturnType<typeof useProject>) {
  return project.data.instance.path.worktree || project.data.instance.path.directory || project.data.project.worktree || ""
}

function Status(props: { on: boolean }) {
  const { theme } = useTheme()
  if (props.on) {
    return <span style={{ fg: theme.success, attributes: TextAttributes.BOLD }}>ON</span>
  }
  return <span style={{ fg: theme.textMuted, attributes: TextAttributes.BOLD }}>OFF</span>
}

export function DialogCrudTools() {
  const project = useProject()
  const dialog = useDialog()
  const toast = useToast()
  const { theme } = useTheme()
  const [busy, setBusy] = createSignal(false)
  const [tick, setTick] = createSignal(0)

  const worktree = createMemo(() => worktreePath(project))

  const [state] = createResource(
    () => ({ wt: worktree(), n: tick() }),
    async ({ wt }) => {
      if (!wt) return { enabled: false, root: "" }
      const crud = await loadCrudState(wt)
      return { enabled: crud.enabled, root: toolsRoot(wt) }
    },
  )

  const options = createMemo((): DialogSelectOption<"on" | "off" | "status">[] => {
    const enabled = state()?.enabled === true
    return [
      {
        value: "on",
        title: "create_tools ON",
        description: "JuLia create_tools: register / update / delete / test_tool",
        footer: enabled ? <Status on={true} /> : undefined,
      },
      {
        value: "off",
        title: "create_tools OFF",
        description: "Hide builder tools (safe). Existing workspace tools still usable.",
        footer: !enabled ? <Status on={false} /> : undefined,
      },
      {
        value: "status",
        title: "Current status",
        description: enabled
          ? "create_tools ON — register/update/delete/test allowed"
          : "create_tools OFF — catalog only (list_workspace_tools + use tools)",
        footer: <Status on={enabled} />,
      },
    ]
  })

  const titleView = createMemo(() => {
    const enabled = state()?.enabled === true
    const root = state()?.root || "tools/"
    return (
      <box flexDirection="column">
        <text attributes={TextAttributes.BOLD}>CRUD tools</text>
        <text fg={theme.textMuted}>
          {root} · now {enabled ? "ON" : "OFF"} · OpenCode defaults unchanged
        </text>
      </box>
    )
  })

  async function apply(next: boolean) {
    const wt = worktree()
    if (!wt) {
      toast.show({ variant: "error", message: "No worktree — open forgeforacli project first", duration: 3000 })
      return
    }
    if (busy()) return
    setBusy(true)
    try {
      const result = await writeForgeCrudEnabled(wt, next)
      notifyForgeCrudChanged()
      setTick((n) => n + 1)
      toast.show({
        variant: "success",
        message: result.enabled ? "CRUD tools ON" : "CRUD tools OFF",
        duration: 2500,
      })
    } catch (e) {
      toast.show({
        variant: "error",
        message: e instanceof Error ? e.message : "Failed to update CRUD flag",
        duration: 3000,
      })
    } finally {
      setBusy(false)
    }
  }

  return (
    <DialogSelect
      title="CRUD tools"
      titleView={titleView()}
      options={options()}
      current={state()?.enabled ? "on" : "off"}
      onSelect={async (option) => {
        if (option.value === "status") {
          toast.show({
            variant: "info",
            message: state()?.enabled ? "CRUD is ON" : "CRUD is OFF",
            duration: 2000,
          })
          return
        }
        if (option.value === "on") {
          await apply(true)
          dialog.clear()
          return
        }
        if (option.value === "off") {
          await apply(false)
          dialog.clear()
        }
      }}
    />
  )
}
