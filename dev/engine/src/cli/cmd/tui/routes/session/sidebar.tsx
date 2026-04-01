import { useSync } from "@tui/context/sync"
import { createMemo, createSignal, For, Match, Show, Switch, type ParentProps } from "solid-js"
import { createStore } from "solid-js/store"
import { selectedForeground, useTheme } from "../../context/theme"
import path from "path"
import type { AssistantMessage } from "@opencode-ai/sdk/v2"
import { Installation } from "@/installation"
import { useKeybind } from "../../context/keybind"
import { useDirectory } from "../../context/directory"
import { useKV } from "../../context/kv"
import { TodoItem } from "../../component/todo-item"
import { useCommandDialog } from "../../component/dialog-command"

export const SESSION_SIDEBAR_WIDTH = 44

type McpItem = {
  status: "connected" | "failed" | "disabled" | "needs_auth" | "needs_client_registration"
  error?: string
}

type ProviderSummary = {
  id: string
  models: Record<
    string,
    {
      cost?: {
        input?: number
      }
      limit?: {
        context?: number
      }
    }
  >
}

function truncateMiddle(value: string, max: number) {
  if (value.length <= max) return value
  if (max <= 3) return value.slice(0, max)
  const lead = Math.ceil((max - 3) / 2)
  const tail = Math.floor((max - 3) / 2)
  return `${value.slice(0, lead)}...${value.slice(-tail)}`
}

function formatDirectory(value: string) {
  const normalized = value.replace(/\\/g, "/")
  const segments = normalized.split("/").filter(Boolean)
  const name = segments.at(-1) ?? normalized
  const parent = segments.slice(0, -1).join("/")
  return {
    name,
    parent,
  }
}

function sumChanges(items: Array<{ additions?: number; deletions?: number }>) {
  return items.reduce(
    (totals, item) => {
      totals.additions += item.additions ?? 0
      totals.deletions += item.deletions ?? 0
      return totals
    },
    { additions: 0, deletions: 0 },
  )
}

function Section(props: ParentProps<{ title: string; summary?: string; collapsible?: boolean; expanded?: boolean; onToggle?: () => void }>) {
  const { theme } = useTheme()
  return (
    <box gap={1}>
      <box
        flexDirection="row"
        justifyContent="space-between"
        gap={1}
        onMouseDown={() => props.collapsible && props.onToggle?.()}
      >
        <text fg={theme.text}>
          <Show when={props.collapsible}>
            <span style={{ fg: theme.textMuted }}>{props.expanded ? "▼" : "▶"} </span>
          </Show>
          <b>{props.title}</b>
        </text>
        <Show when={props.summary}>
          <text fg={theme.textMuted} wrapMode="none">
            {props.summary}
          </text>
        </Show>
      </box>
      <Show when={!props.collapsible || props.expanded}>{props.children}</Show>
    </box>
  )
}

function Metric(props: { label: string; value: string; tone?: "default" | "success" | "warning" | "error" }) {
  const { theme } = useTheme()
  const color = createMemo(() => {
    switch (props.tone) {
      case "success":
        return theme.success
      case "warning":
        return theme.warning
      case "error":
        return theme.error
      default:
        return theme.text
    }
  })

  return (
    <box backgroundColor={theme.backgroundPanel} paddingLeft={1} paddingRight={1}>
      <text fg={theme.textMuted}>{props.label} </text>
      <text fg={color()}>
        <b>{props.value}</b>
      </text>
    </box>
  )
}

function ActionPill(props: {
  label: string
  active?: boolean
  accent?: "primary" | "secondary"
  onSelect: () => void
}) {
  const themeState = useTheme()
  const theme = themeState.theme
  const [hover, setHover] = createSignal(false)

  const accent = createMemo(() => (props.accent === "secondary" ? theme.secondary : theme.primary))
  const background = createMemo(() => {
    if (props.active) return accent()
    return hover() ? theme.backgroundElement : theme.backgroundPanel
  })
  const foreground = createMemo(() => {
    if (props.active) return selectedForeground(theme, accent())
    return hover() ? theme.text : theme.textMuted
  })

  return (
    <box
      backgroundColor={background()}
      paddingLeft={1}
      paddingRight={1}
      onMouseOver={() => setHover(true)}
      onMouseOut={() => setHover(false)}
      onMouseUp={props.onSelect}
    >
      <text fg={foreground()} wrapMode="none">
        <b>{props.label}</b>
      </text>
    </box>
  )
}

function StatusRow(props: { label: string; value: string; tone?: "default" | "success" | "warning" | "error" }) {
  const { theme } = useTheme()
  const color = createMemo(() => {
    switch (props.tone) {
      case "success":
        return theme.success
      case "warning":
        return theme.warning
      case "error":
        return theme.error
      default:
        return theme.text
    }
  })

  return (
    <box flexDirection="row" justifyContent="space-between" gap={1}>
      <text fg={theme.textMuted}>{props.label}</text>
      <text fg={color()} wrapMode="none">
        {props.value}
      </text>
    </box>
  )
}

function FileRow(props: { file: string; additions: number; deletions: number }) {
  const { theme } = useTheme()
  const filename = createMemo(() => path.basename(props.file))
  const directory = createMemo(() => {
    const dir = path.dirname(props.file)
    return dir === "." ? "" : truncateMiddle(dir.replace(/\\/g, "/"), 26)
  })
  const extension = createMemo(() => {
    const ext = path.extname(props.file).replace(/^\./, "")
    return ext ? ext.slice(0, 6) : "file"
  })

  return (
    <box border={["left"]} borderColor={theme.borderSubtle} paddingLeft={1} gap={0}>
      <box flexDirection="row" justifyContent="space-between" gap={1}>
        <text fg={theme.text} wrapMode="none">
          <b>{truncateMiddle(filename(), 22)}</b>
        </text>
        <text fg={theme.textMuted} wrapMode="none">
          {extension()}
        </text>
      </box>
      <Show when={directory()}>
        <text fg={theme.textMuted}>{directory()}</text>
      </Show>
      <box flexDirection="row" gap={1}>
        <Show when={props.additions > 0}>
          <text fg={theme.diffAdded}>+{props.additions}</text>
        </Show>
        <Show when={props.deletions > 0}>
          <text fg={theme.diffRemoved}>-{props.deletions}</text>
        </Show>
        <Show when={props.additions === 0 && props.deletions === 0}>
          <text fg={theme.textMuted}>no line delta</text>
        </Show>
      </box>
    </box>
  )
}

export function Sidebar(props: { sessionID: string; overlay?: boolean }) {
  const sync = useSync()
  const themeState = useTheme()
  const theme = themeState.theme
  const command = useCommandDialog()
  const session = createMemo(() => sync.session.get(props.sessionID)!)
  const diff = createMemo(() =>
    [...(sync.data.session_diff[props.sessionID] ?? [])].sort(
      (a, b) => b.additions + b.deletions - (a.additions + a.deletions) || a.file.localeCompare(b.file),
    ),
  )
  const todo = createMemo(() => sync.data.todo[props.sessionID] ?? [])
  const openTodo = createMemo(() => todo().filter((item) => item.status !== "completed"))
  const messages = createMemo(() => sync.data.message[props.sessionID] ?? [])
  const providers = createMemo(() => sync.data.provider as ProviderSummary[])

  const [expanded, setExpanded] = createStore({
    mcp: true,
    diff: true,
    todo: true,
    lsp: true,
  })

  const mcpEntries = createMemo<[string, McpItem][]>(() =>
    Object.entries(sync.data.mcp as Record<string, McpItem>).sort(([a], [b]) => a.localeCompare(b)),
  )
  const connectedMcpCount = createMemo(() => mcpEntries().filter(([_, item]) => item.status === "connected").length)
  const errorMcpCount = createMemo(
    () =>
      mcpEntries().filter(
        ([_, item]) =>
          item.status === "failed" || item.status === "needs_auth" || item.status === "needs_client_registration",
      ).length,
  )

  const cost = createMemo(() => {
    const total = messages().reduce((sum, x) => sum + (x.role === "assistant" ? x.cost : 0), 0)
    return new Intl.NumberFormat("en-US", {
      style: "currency",
      currency: "USD",
    }).format(total)
  })

  const context = createMemo(() => {
    const last = messages().findLast((x) => x.role === "assistant" && x.tokens.output > 0) as AssistantMessage
    if (!last) return
    const total =
      last.tokens.input + last.tokens.output + last.tokens.reasoning + last.tokens.cache.read + last.tokens.cache.write
    const model = providers().find((x) => x.id === last.providerID)?.models[last.modelID]
    return {
      tokens: total.toLocaleString(),
      percentage: model?.limit.context ? Math.round((total / model.limit.context) * 100) : null,
    }
  })

  const directory = useDirectory()
  const kv = useKV()
  const keybind = useKeybind()
  const hasProviders = createMemo(() =>
    providers().some((x) => x.id !== "opencode" || Object.values(x.models).some((y) => y.cost?.input !== 0)),
  )
  const gettingStartedDismissed = createMemo(() => kv.get("dismissed_getting_started", false))
  const totals = createMemo(() => sumChanges(diff()))
  const project = createMemo(() => formatDirectory(directory()))
  const themeLabel = createMemo(() => {
    const active = themeState.selected === "system" ? "System" : themeState.selected
    return truncateMiddle(active, 18)
  })

  return (
    <Show when={session()}>
      <box
        backgroundColor={theme.backgroundPanel}
        width={SESSION_SIDEBAR_WIDTH}
        height="100%"
        paddingTop={1}
        paddingBottom={1}
        paddingLeft={2}
        paddingRight={2}
        position={props.overlay ? "absolute" : "relative"}
      >
        <scrollbox
          flexGrow={1}
          verticalScrollbarOptions={{
            trackOptions: {
              backgroundColor: theme.background,
              foregroundColor: theme.borderActive,
            },
          }}
        >
          <box flexShrink={0} gap={2} paddingRight={1}>
            <box backgroundColor={theme.backgroundElement} border={["left"]} borderColor={theme.primary} paddingLeft={2} paddingRight={1} paddingTop={1} paddingBottom={1} gap={1}>
              <text fg={theme.textMuted}>Workspace</text>
              <text fg={theme.text} wrapMode="word">
                <b>{session().title}</b>
              </text>
              <Show when={session().share?.url}>
                <text fg={theme.textMuted}>{truncateMiddle(session().share!.url, 34)}</text>
              </Show>
              <box flexDirection="row" gap={1} flexWrap="wrap">
                <Metric label="Context" value={context()?.percentage != null ? `${context()!.percentage}%` : "--"} />
                <Metric label="Cost" value={cost()} />
                <Metric
                  label="Files"
                  value={String(diff().length)}
                  tone={diff().length > 0 ? "warning" : "default"}
                />
              </box>
            </box>

            <Section title="Appearance" summary={themeState.mode() === "dark" ? "dark" : "light"}>
              <box gap={1}>
                <box flexDirection="row" gap={1}>
                  <ActionPill label="Dark" active={themeState.mode() === "dark"} onSelect={() => themeState.setMode("dark")} />
                  <ActionPill label="Light" active={themeState.mode() === "light"} onSelect={() => themeState.setMode("light")} />
                  <ActionPill
                    label="Themes"
                    accent="secondary"
                    onSelect={() => command.trigger("theme.switch")}
                  />
                </box>
                <text fg={theme.textMuted}>
                  {themeLabel()} <span style={{ fg: theme.text }}>·</span> {keybind.print("theme_list")}
                </text>
              </box>
            </Section>

            <Section
              title="Changed Files"
              summary={
                diff().length > 0 ? `${diff().length} files · +${totals().additions} -${totals().deletions}` : "clean"
              }
              collapsible={diff().length > 3}
              expanded={expanded.diff}
              onToggle={() => diff().length > 3 && setExpanded("diff", !expanded.diff)}
            >
              <Switch>
                <Match when={diff().length > 0}>
                  <box gap={1}>
                    <For each={diff()}>{(item) => <FileRow file={item.file} additions={item.additions} deletions={item.deletions} />}</For>
                  </box>
                </Match>
                <Match when={true}>
                  <text fg={theme.textMuted}>No modified files in this session.</text>
                </Match>
              </Switch>
            </Section>

            <Show when={openTodo().length > 0}>
              <Section
                title="Todo"
                summary={`${openTodo().length} open`}
                collapsible={openTodo().length > 2}
                expanded={expanded.todo}
                onToggle={() => openTodo().length > 2 && setExpanded("todo", !expanded.todo)}
              >
                <box gap={0}>
                  <For each={openTodo()}>{(item) => <TodoItem status={item.status} content={item.content} />}</For>
                </box>
              </Section>
            </Show>

            <Show when={mcpEntries().length > 0 || sync.data.lsp.length > 0}>
              <Section title="Runtime" summary={`${connectedMcpCount()} MCP · ${sync.data.lsp.length} LSP`}>
                <box gap={1}>
                  <Show when={mcpEntries().length > 0}>
                    <Section
                      title="MCP"
                      summary={
                        errorMcpCount() > 0
                          ? `${connectedMcpCount()} active · ${errorMcpCount()} issues`
                          : `${connectedMcpCount()} active`
                      }
                      collapsible={mcpEntries().length > 2}
                      expanded={expanded.mcp}
                      onToggle={() => mcpEntries().length > 2 && setExpanded("mcp", !expanded.mcp)}
                    >
                      <box gap={0}>
                        <For each={mcpEntries()}>
                          {([name, item]) => (
                            <StatusRow
                              label={name}
                              value={
                                item.status === "connected"
                                  ? "Connected"
                                  : item.status === "failed"
                                    ? "Failed"
                                    : item.status === "disabled"
                                      ? "Disabled"
                                      : item.status === "needs_auth"
                                        ? "Needs auth"
                                        : "Needs client ID"
                              }
                              tone={
                                item.status === "connected"
                                  ? "success"
                                  : item.status === "failed" || item.status === "needs_client_registration"
                                    ? "error"
                                    : item.status === "needs_auth"
                                      ? "warning"
                                      : "default"
                              }
                            />
                          )}
                        </For>
                      </box>
                    </Section>
                  </Show>

                  <Show when={sync.data.lsp.length > 0}>
                    <Section
                      title="LSP"
                      summary={`${sync.data.lsp.length} active`}
                      collapsible={sync.data.lsp.length > 2}
                      expanded={expanded.lsp}
                      onToggle={() => sync.data.lsp.length > 2 && setExpanded("lsp", !expanded.lsp)}
                    >
                      <box gap={0}>
                        <For each={sync.data.lsp}>
                          {(item) => (
                            <StatusRow
                              label={item.id}
                              value={truncateMiddle(item.root.replace(/\\/g, "/"), 18)}
                              tone={item.status === "connected" ? "success" : "error"}
                            />
                          )}
                        </For>
                      </box>
                    </Section>
                  </Show>
                </box>
              </Section>
            </Show>
          </box>
        </scrollbox>

        <box flexShrink={0} gap={1} paddingTop={1}>
          <Show when={!hasProviders() && !gettingStartedDismissed()}>
            <box gap={0}>
              <text fg={theme.text}>
                <b>Connect a provider</b> <span style={{ fg: theme.textMuted }}>/connect</span>
              </text>
              <text fg={theme.textMuted}>Free models are ready now. Add GPT, Claude, Gemini, and more when needed.</text>
              <text fg={theme.textMuted} onMouseDown={() => kv.set("dismissed_getting_started", true)}>
                Dismiss
              </text>
            </box>
          </Show>

          <box border={["top"]} borderColor={theme.borderSubtle} paddingTop={1} gap={0}>
            <text fg={theme.text}>
              <b>{project().name}</b>
            </text>
            <Show when={project().parent}>
              <text fg={theme.textMuted}>{truncateMiddle(project().parent, 36)}</text>
            </Show>
            <text fg={theme.textMuted}>
              <span style={{ fg: theme.success }}>•</span> OpenCode <span style={{ fg: theme.text }}>{Installation.VERSION}</span>
              <span style={{ fg: theme.textMuted }}> · </span>
              {themeState.mode()}
            </text>
          </box>
        </box>
      </box>
    </Show>
  )
}
