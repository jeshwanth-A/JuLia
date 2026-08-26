import { Effect, Schema } from "effect"
import * as Tool from "./tool"
import { InstanceState } from "@/effect/instance-state"
import {
  CREATE_TOOLS_IDS,
  deleteWorkspaceTool,
  formatToolsInventory,
  isCreateToolsEnabled,
  listWorkspaceTools,
  loadCapabilities,
  registerWorkspaceTool,
  testWorkspaceTool,
  updateWorkspaceTool,
} from "@/workspace-tools/store"

function requireCreateTools(worktree: string) {
  return Effect.gen(function* () {
    const caps = yield* Effect.promise(() => loadCapabilities(worktree))
    if (!isCreateToolsEnabled(caps)) {
      return yield* Effect.fail(
        new Error(
          "create_tools is OFF (JuLia capability). Enable with /crud-tools on before register/update/delete/test_tool.",
        ),
      )
    }
    return caps
  })
}

export const RegisterToolParameters = Schema.Struct({
  id: Schema.String.annotate({
    description: "Tool id (lowercase, [a-z][a-z0-9_-]*). Becomes tools/<id>.ts",
  }),
  description: Schema.String.annotate({ description: "What the tool does (shown to the model)" }),
  source: Schema.optional(Schema.String).annotate({
    description:
      "Optional full TypeScript source using @opencode-ai/plugin tool(). If omitted, a stub tool is generated.",
  }),
})

export const UpdateToolParameters = Schema.Struct({
  id: Schema.String.annotate({ description: "Existing workspace tool id" }),
  description: Schema.optional(Schema.String),
  source: Schema.optional(Schema.String).annotate({ description: "Replace tool source" }),
  enabled: Schema.optional(Schema.Boolean),
})

export const DeleteToolParameters = Schema.Struct({
  id: Schema.String.annotate({ description: "Workspace tool id to delete" }),
})

export const TestToolParameters = Schema.Struct({
  id: Schema.String.annotate({ description: "Workspace tool id to smoke-test" }),
  args_json: Schema.optional(Schema.String).annotate({
    description: 'Optional JSON object of args, e.g. {"input":"hello"}',
  }),
})

export const ListWorkspaceToolsParameters = Schema.Struct({
  include_disabled: Schema.optional(Schema.Boolean).annotate({
    description: "Include disabled tools (default false)",
  }),
})

export const RegisterTool = Tool.define(
  "register_tool",
  Effect.succeed({
    description:
      "JuLia create_tools: create a workspace tool under tools/. Requires /crud-tools on. Reload session after create.",
    parameters: RegisterToolParameters,
    execute: (params: Schema.Schema.Type<typeof RegisterToolParameters>, ctx: Tool.Context) =>
      Effect.gen(function* () {
        const instance = yield* InstanceState.context
        yield* requireCreateTools(instance.worktree)
        yield* ctx.ask({
          permission: "register_tool",
          patterns: [params.id],
          always: ["*"],
          metadata: { id: params.id },
        })
        const entry = yield* Effect.tryPromise({
          try: () =>
            registerWorkspaceTool(instance.worktree, {
              id: params.id,
              description: params.description,
              source: params.source,
            }),
          catch: (e) => (e instanceof Error ? e : new Error(String(e))),
        })
        return {
          title: `registered ${entry.id}`,
          output: [
            `Registered workspace tool "${entry.id}" → tools/${entry.file}`,
            entry.description ? `Description: ${entry.description}` : "",
            "Recommended: call test_tool next, then start a new session so the tool reloads.",
          ]
            .filter(Boolean)
            .join("\n"),
          metadata: { entry },
        }
      }),
  }),
)

export const UpdateTool = Tool.define(
  "update_tool",
  Effect.succeed({
    description: "JuLia create_tools: update a workspace tool under tools/. Requires /crud-tools on.",
    parameters: UpdateToolParameters,
    execute: (params: Schema.Schema.Type<typeof UpdateToolParameters>, ctx: Tool.Context) =>
      Effect.gen(function* () {
        const instance = yield* InstanceState.context
        yield* requireCreateTools(instance.worktree)
        yield* ctx.ask({
          permission: "update_tool",
          patterns: [params.id],
          always: ["*"],
          metadata: { id: params.id },
        })
        const entry = yield* Effect.tryPromise({
          try: () =>
            updateWorkspaceTool(instance.worktree, {
              id: params.id,
              description: params.description,
              source: params.source,
              enabled: params.enabled,
            }),
          catch: (e) => (e instanceof Error ? e : new Error(String(e))),
        })
        return {
          title: `updated ${entry.id}`,
          output: `Updated workspace tool "${entry.id}" (${entry.file}). Prefer test_tool; reload session if source changed.`,
          metadata: { entry },
        }
      }),
  }),
)

export const DeleteTool = Tool.define(
  "delete_tool",
  Effect.succeed({
    description: "JuLia create_tools: delete a workspace tool from tools/. Requires /crud-tools on.",
    parameters: DeleteToolParameters,
    execute: (params: Schema.Schema.Type<typeof DeleteToolParameters>, ctx: Tool.Context) =>
      Effect.gen(function* () {
        const instance = yield* InstanceState.context
        yield* requireCreateTools(instance.worktree)
        yield* ctx.ask({
          permission: "delete_tool",
          patterns: [params.id],
          always: ["*"],
          metadata: { id: params.id },
        })
        yield* Effect.tryPromise({
          try: () => deleteWorkspaceTool(instance.worktree, params.id),
          catch: (e) => (e instanceof Error ? e : new Error(String(e))),
        })
        return {
          title: `deleted ${params.id}`,
          output: `Deleted workspace tool "${params.id}" from tools/. Reload session to drop it from the live registry.`,
          metadata: { id: params.id },
        }
      }),
  }),
)

export const TestTool = Tool.define(
  "test_tool",
  Effect.succeed({
    description:
      "JuLia create_tools: smoke-test a workspace tool by loading and executing it once. Requires /crud-tools on.",
    parameters: TestToolParameters,
    execute: (params: Schema.Schema.Type<typeof TestToolParameters>, ctx: Tool.Context) =>
      Effect.gen(function* () {
        const instance = yield* InstanceState.context
        yield* requireCreateTools(instance.worktree)
        yield* ctx.ask({
          permission: "test_tool",
          patterns: [params.id],
          always: ["*"],
          metadata: { id: params.id },
        })
        let args: Record<string, unknown> = {}
        if (params.args_json?.trim()) {
          try {
            const parsed = JSON.parse(params.args_json) as unknown
            if (parsed && typeof parsed === "object" && !Array.isArray(parsed)) {
              args = parsed as Record<string, unknown>
            } else {
              return yield* Effect.fail(new Error("args_json must be a JSON object"))
            }
          } catch (e) {
            return yield* Effect.fail(
              new Error(`Invalid args_json: ${e instanceof Error ? e.message : String(e)}`),
            )
          }
        }
        const result = yield* Effect.tryPromise({
          try: () => testWorkspaceTool(instance.worktree, { id: params.id, args }),
          catch: (e) => (e instanceof Error ? e : new Error(String(e))),
        })
        return {
          title: `tested ${params.id}`,
          output: result.ok
            ? `test_tool OK for "${params.id}":\n${result.output}`
            : `test_tool failed for "${params.id}"`,
          metadata: { result },
        }
      }),
  }),
)

export const ListWorkspaceToolsTool = Tool.define(
  "list_workspace_tools",
  Effect.succeed({
    description:
      "JuLia use_existing_tools: list workspace tools under tools/ (not OpenCode builtins). Always safe to call.",
    parameters: ListWorkspaceToolsParameters,
    execute: (params: Schema.Schema.Type<typeof ListWorkspaceToolsParameters>, _ctx: Tool.Context) =>
      Effect.gen(function* () {
        const instance = yield* InstanceState.context
        const caps = yield* Effect.promise(() => loadCapabilities(instance.worktree))
        if (!caps.use_existing_tools) {
          return {
            title: "workspace tools blocked",
            output: "use_existing_tools is OFF for this workspace.",
            metadata: { tools: [] },
          }
        }
        const tools = yield* Effect.promise(() => listWorkspaceTools(instance.worktree))
        const rows = params.include_disabled ? tools : tools.filter((t) => t.enabled)
        const inventory = yield* Effect.promise(() => formatToolsInventory(instance.worktree))
        return {
          title: `${rows.length} workspace tools`,
          output: inventory,
          metadata: { tools: rows, capabilities: caps },
        }
      }),
  }),
)

export const workspaceCrudToolIds = CREATE_TOOLS_IDS
export const workspaceMetaToolIds = ["list_workspace_tools", ...CREATE_TOOLS_IDS] as const
