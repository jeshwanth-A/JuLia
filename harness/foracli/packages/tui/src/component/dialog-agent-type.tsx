import { createMemo } from "solid-js"
import { TextAttributes } from "@opentui/core"
import { useLocal } from "../context/local"
import { DialogSelect } from "../ui/dialog-select"
import { useDialog } from "../ui/dialog"
import { useTheme } from "../context/theme"
import { useToast } from "../ui/toast"

/** Forge hierarchy agent types — matches packages/opencode agent-type. */
const AGENT_TYPES = [
  {
    value: "single",
    title: "single",
    description: "Child / worker — executes only, no allocation",
  },
  {
    value: "multi",
    title: "multi",
    description: "Parent — children only (worker/reviewer), parallel OK",
  },
  {
    value: "super",
    title: "super",
    description: "Parent with parent-access — multi parents and/or children",
  },
] as const

function RoleBadge(props: { kind: "child" | "parent" | "owner" }) {
  const { theme } = useTheme()
  const label = props.kind === "child" ? "child" : props.kind === "parent" ? "parent" : "owner"
  const fg = props.kind === "child" ? theme.textMuted : props.kind === "parent" ? theme.info : theme.accent
  return (
    <span style={{ fg, attributes: TextAttributes.BOLD }}>
      {label}
    </span>
  )
}

export function DialogAgentType() {
  const local = useLocal()
  const dialog = useDialog()
  const toast = useToast()

  const available = createMemo(() => {
    const names = new Set(local.agent.list().map((a) => a.name))
    return AGENT_TYPES.filter((t) => names.has(t.value))
  })

  const options = createMemo(() =>
    available().map((item) => ({
      value: item.value,
      title: item.title,
      description: item.description,
      footer:
        item.value === "single" ? (
          <RoleBadge kind="child" />
        ) : item.value === "multi" ? (
          <RoleBadge kind="parent" />
        ) : (
          <RoleBadge kind="owner" />
        ),
    })),
  )

  return (
    <DialogSelect
      title="Agent type"
      current={local.agent.current()?.name}
      options={options()}
      emptyView={
        <box paddingLeft={1} paddingRight={1}>
          <text>
            No hierarchy agents (single/multi/super) loaded. Run forgeforacli from this repo so native agent types are
            available.
          </text>
        </box>
      }
      onSelect={(option) => {
        local.agent.set(option.value)
        toast.show({
          variant: "success",
          message: `Agent type: ${option.value}`,
          duration: 2000,
        })
        dialog.clear()
      }}
    />
  )
}
