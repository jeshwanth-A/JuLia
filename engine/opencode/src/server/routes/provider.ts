import { Hono } from "hono"
import { describeRoute, validator, resolver } from "hono-openapi"
import z from "zod"
import { Auth } from "../../auth"
import { Config } from "../../config/config"
import { Provider } from "../../provider/provider"
import { ModelsDev } from "../../provider/models"
import { ProviderAuth } from "../../provider/auth"
import { ProviderTransform } from "../../provider/transform"
import { variantOptions } from "./chat-variant"
import { mapValues, mergeDeep } from "remeda"
import { APICallError, generateText, jsonSchema, tool, wrapLanguageModel, type ModelMessage } from "ai"
import { errors } from "../error"
import { lazy } from "../../util/lazy"
import { Instance } from "../../project/instance"
import { Installation } from "../../installation"

const ProviderDirectoryItem = Provider.Info.extend({
  disconnected: z.boolean().optional(),
})

const ChatContentBlock = z.record(z.string(), z.any())
const ChatToolCall = z.object({
  id: z.string().min(1),
  name: z.string().min(1),
  arguments: z.record(z.string(), z.any()).optional(),
})
const ChatTool = z.object({
  name: z.string().min(1),
  description: z.string().optional(),
  input_schema: z.record(z.string(), z.any()).optional(),
})
const ChatMessage = z.object({
  role: z.enum(["system", "user", "assistant", "tool"]),
  content: z.union([z.string(), z.array(ChatContentBlock)]),
  tool_calls: z.array(ChatToolCall).optional(),
  tool_call_id: z.string().optional(),
  name: z.string().optional(),
})
const ProviderChatRequest = z.object({
  providerID: z.string().min(1),
  modelID: z.string().min(1),
  messages: z.array(ChatMessage).default([]),
  system: z.array(z.string()).optional(),
  temperature: z.number().optional(),
  maxOutputTokens: z.number().int().positive().optional(),
  timeoutSeconds: z.number().int().positive().max(600).optional(),
  sessionID: z.string().optional(),
  tools: z.array(ChatTool).optional(),
  variant: z.string().optional(),
})

function normalizeMessageContent(content: string | z.infer<typeof ChatContentBlock>[]): ModelMessage["content"] {
  if (typeof content === "string") {
    return content
  }

  const parts: unknown[] = []
  for (const block of content) {
    const blockType = String(block.type ?? "").trim().toLowerCase()
    if (blockType === "text") {
      const text = String(block.text ?? "").trim()
      if (text) parts.push({ type: "text", text })
      continue
    }

    if (blockType === "image") {
      const source = block.source
      if (source && typeof source === "object" && !Array.isArray(source)) {
        const data = String(source.data ?? "").trim()
        const mediaType = String(source.media_type ?? source.mediaType ?? "image/png").trim() || "image/png"
        if (data) {
          parts.push({ type: "image", image: `data:${mediaType};base64,${data}` })
          continue
        }
      }

      const image = block.image ?? block.image_url?.url
      if (typeof image === "string" && image.trim()) {
        parts.push({ type: "image", image: image.trim() })
      }
      continue
    }

    if (blockType === "audio" || blockType === "input_audio" || blockType === "file") {
      if (blockType === "input_audio" && block.input_audio && typeof block.input_audio === "object") {
        const data = String(block.input_audio.data ?? "").trim()
        const format = String(block.input_audio.format ?? "wav").trim().toLowerCase()
        if (data) {
          const mediaType = format.startsWith("audio/") ? format : `audio/${format}`
          parts.push({
            type: "file",
            data,
            mediaType,
          })
          continue
        }
      }

      const source = block.source
      let data = ""
      let mediaType = "audio/wav"
      if (source && typeof source === "object" && !Array.isArray(source)) {
        data = String(source.data ?? "").trim()
        mediaType = String(source.media_type ?? source.mediaType ?? "audio/wav").trim() || "audio/wav"
      } else {
        data = String(block.data ?? block.url ?? "").trim()
        mediaType = String(block.mediaType ?? block.media_type ?? block.mime_type ?? block.mime ?? "audio/wav").trim() || "audio/wav"
      }

      if (data) {
        parts.push({
          type: "file",
          data,
          mediaType,
        })
      }
      continue
    }
  }

  return (parts.length > 0 ? parts : "") as ModelMessage["content"]
}

function normalizeMessages(input: z.infer<typeof ProviderChatRequest>): ModelMessage[] {
  const messages: ModelMessage[] = []
  for (const system of input.system ?? []) {
    const content = system.trim()
    if (content) {
      messages.push({ role: "system", content })
    }
  }
  for (const message of input.messages) {
    if (message.role === "assistant" && message.tool_calls?.length) {
      const parts: unknown[] = []
      const text = typeof message.content === "string" ? message.content.trim() : ""
      if (text) {
        parts.push({ type: "text", text })
      }
      for (const call of message.tool_calls) {
        parts.push({
          type: "tool-call",
          toolCallId: call.id,
          toolName: call.name,
          input: call.arguments ?? {},
        })
      }
      messages.push({
        role: "assistant",
        content: parts as ModelMessage["content"],
      } as ModelMessage)
      continue
    }
    if (message.role === "tool") {
      const text =
        typeof message.content === "string"
          ? message.content
          : JSON.stringify(message.content ?? "")
      messages.push({
        role: "tool",
        content: [
          {
            type: "tool-result",
            toolCallId: message.tool_call_id || "tool",
            toolName: message.name || "tool",
            output: { type: "text", value: text },
          },
        ],
      } as ModelMessage)
      continue
    }
    const content = normalizeMessageContent(message.content)
    if (content === "" || (Array.isArray(content) && content.length === 0)) {
      continue
    }
    messages.push({
      role: message.role,
      content,
    } as ModelMessage)
  }
  return ensureNotModelLast(messages, input.providerID, input.modelID)
}

function ensureNotModelLast(messages: ModelMessage[], providerID: string, modelID: string): ModelMessage[] {
  if (messages.length === 0) {
    return messages
  }
  const last = messages[messages.length - 1]
  if (last.role !== "assistant") {
    return messages
  }
  const content = last.content
  if (Array.isArray(content)) {
    const calls = content.filter((part) => part && typeof part === "object" && part.type === "tool-call") as Array<{
      toolCallId?: string
      toolName?: string
    }>
    if (calls.length) {
      messages.push({
        role: "tool",
        content: calls.map((call) => ({
          type: "tool-result" as const,
          toolCallId: String(call.toolCallId || "tool"),
          toolName: String(call.toolName || "tool"),
          output: { type: "text" as const, value: "(no result)" },
        })),
      } as ModelMessage)
      return messages
    }
  }
  messages.push({ role: "user", content: "Continue." })
  return messages
}

function toSdkTools(tools: z.infer<typeof ChatTool>[] | undefined) {
  if (!tools?.length) {
    return undefined
  }
  const out: Record<string, ReturnType<typeof tool>> = {}
  for (const item of tools) {
    const schema =
      item.input_schema && typeof item.input_schema === "object"
        ? item.input_schema
        : { type: "object", properties: {} }
    out[item.name] = tool({
      description: item.description || item.name,
      inputSchema: jsonSchema(schema),
    })
  }
  return out
}

async function getStoredAuth(providerID: string) {
  return (await Auth.all({ includeDisconnected: true }))[providerID]
}

async function restoreStoredAuth(providerID: string, previous: Awaited<ReturnType<typeof getStoredAuth>>) {
  if (!previous) {
    await Auth.remove(providerID)
    return
  }
  await Auth.set(providerID, previous)
  if (previous.disconnected) {
    await Auth.disconnect(providerID)
  }
}

export const ProviderRoutes = lazy(() =>
  new Hono()
    .get(
      "/",
      describeRoute({
        summary: "List providers",
        description: "Get a list of all available AI providers, including both available and connected ones.",
        operationId: "provider.list",
        responses: {
          200: {
            description: "List of providers",
            content: {
              "application/json": {
                schema: resolver(
                  z.object({
                    all: ProviderDirectoryItem.array(),
                    default: z.record(z.string(), z.string()),
                    connected: z.array(z.string()),
                  }),
                ),
              },
            },
          },
        },
      }),
      async (c) => {
        const config = await Config.get()
        const disabled = new Set(config.disabled_providers ?? [])
        const enabled = config.enabled_providers ? new Set(config.enabled_providers) : undefined

        const allProviders = await ModelsDev.get()
        const filteredProviders: Record<string, Provider.Info> = {}
        for (const [key, value] of Object.entries(allProviders)) {
          if ((enabled ? enabled.has(key) : true) && !disabled.has(key)) {
            filteredProviders[key] = Provider.fromModelsDevProvider(value)
          }
        }

        for (const [providerID, provider] of Object.entries(config.provider ?? {})) {
          if ((enabled ? enabled.has(providerID) : true) && !disabled.has(providerID)) {
            filteredProviders[providerID] = Provider.fromConfigProvider(providerID, provider, filteredProviders[providerID])
          }
        }

        const connected = await Provider.list()
        const storedAuth = await Auth.all({ includeDisconnected: true })
        const authConnected = new Set(
          Object.entries(storedAuth)
            .filter(([, auth]) => !auth.disconnected)
            .map(([providerID]) => providerID),
        )
        const connectedProviders = Object.entries(connected).filter(([providerID, provider]) => {
          if (authConnected.has(providerID)) {
            return true
          }
          if (provider.source === "env") {
            return true
          }
          if (provider.source !== "config") {
            return false
          }
          const key = typeof provider.key === "string" ? provider.key.trim() : ""
          const configApiKey = typeof provider.options?.apiKey === "string" ? provider.options.apiKey.trim() : ""
          return Boolean(key || configApiKey)
        })
        const providers = Object.assign({}, filteredProviders, connected) as Record<
          string,
          z.infer<typeof ProviderDirectoryItem>
        >

        for (const [providerID, auth] of Object.entries(storedAuth)) {
          if (!auth.disconnected || !providers[providerID]) {
            continue
          }
          providers[providerID] = {
            ...providers[providerID],
            disconnected: true,
          }
        }

        return c.json({
          all: Object.values(providers),
          default: mapValues(providers, (item) => Provider.sort(Object.values(item.models))[0].id),
          connected: connectedProviders.map(([providerID]) => providerID),
        })
      },
    )
    .post(
      "/chat",
      describeRoute({
        summary: "Run a provider chat completion",
        description:
          "Execute a plain-text chat completion through any provider/model available in the embedded runtime.",
        operationId: "provider.chat",
        responses: {
          200: {
            description: "Provider chat response",
            content: {
              "application/json": {
                schema: resolver(
                  z.object({
                    text: z.string(),
                    providerID: z.string(),
                    modelID: z.string(),
                    finishReason: z.string().optional(),
                    usage: z.any().optional(),
                    toolCalls: z
                      .array(
                        z.object({
                          id: z.string(),
                          name: z.string(),
                          arguments: z.record(z.string(), z.any()),
                        }),
                      )
                      .optional(),
                  }),
                ),
              },
            },
          },
          ...errors(400),
        },
      }),
      validator("json", ProviderChatRequest),
      async (c) => {
        const input = c.req.valid("json")
        const sessionID = input.sessionID?.trim() || "forge-provider-bridge"

        try {
          const model = await Provider.getModel(input.providerID, input.modelID)
          const [language, provider] = await Promise.all([
            Provider.getLanguage(model),
            Provider.getProvider(input.providerID),
          ])
          if (!provider) {
            return c.json({ message: `Provider ${input.providerID} is not available in the runtime.` }, { status: 400 })
          }

          const options = mergeDeep(
            ProviderTransform.options({
              model,
              sessionID,
              providerOptions: provider.options,
            }),
            mergeDeep(model.options, variantOptions(model.variants, input.variant)),
          ) as Record<string, any>
          const timeoutMs = Math.max(1, input.timeoutSeconds ?? 300) * 1000
          const messages = normalizeMessages(input)
          if (messages.length === 0) {
            return c.json({ message: "At least one chat message is required." }, { status: 400 })
          }

          const sdkTools = toSdkTools(input.tools)
          const result = await generateText({
            model: wrapLanguageModel({
              model: language,
              middleware: [
                {
                  async transformParams(args) {
                    if (args.type === "generate") {
                      // @ts-expect-error AI SDK exposes prompt on generate params.
                      args.params.prompt = ProviderTransform.message(args.params.prompt, model, options)
                    }
                    return args.params
                  },
                },
              ],
            }),
            messages,
            tools: sdkTools,
            temperature: model.capabilities.temperature
              ? (input.temperature ?? ProviderTransform.temperature(model))
              : undefined,
            providerOptions: ProviderTransform.providerOptions(model, options),
            maxOutputTokens: Math.min(
              input.maxOutputTokens ?? ProviderTransform.maxOutputTokens(model),
              ProviderTransform.maxOutputTokens(model),
            ),
            headers: {
              ...(input.providerID !== "anthropic"
                ? {
                    "User-Agent": `opencode/${Installation.VERSION}`,
                  }
                : undefined),
              ...model.headers,
            },
            maxRetries: 0,
            abortSignal: AbortSignal.timeout(timeoutMs),
          })

          const text = result.text.trim()
          const toolCalls = (result.toolCalls ?? []).map((call) => ({
            id: String(call.toolCallId || ""),
            name: String(call.toolName || ""),
            arguments:
              call.input && typeof call.input === "object" && !Array.isArray(call.input)
                ? (call.input as Record<string, unknown>)
                : {},
          })).filter((call) => call.name)
          if (!text && toolCalls.length === 0) {
            return c.json({ message: `${provider.name} returned an empty response.` }, { status: 400 })
          }
          return c.json({
            text,
            providerID: model.providerID,
            modelID: model.id,
            finishReason: result.finishReason,
            usage: result.usage,
            toolCalls,
          })
        } catch (error) {
          if (APICallError.isInstance(error)) {
            const base = error.message.trim() || `Failed to run ${input.providerID}/${input.modelID}.`
            let detail = ""
            if (error.responseBody?.trim()) {
              try {
                const parsed = JSON.parse(error.responseBody)
                const err = parsed?.error ?? parsed
                const parts = [err?.metadata?.raw, err?.metadata?.remedy_hint].filter(
                  (v: unknown) => typeof v === "string" && v.trim(),
                )
                detail = parts.length ? parts.join(" ") : String(err?.message ?? "")
              } catch {
                detail = error.responseBody.length > 500 ? `${error.responseBody.slice(0, 500)}…` : error.responseBody
              }
            }
            const message = detail && !base.includes(detail) ? `${base}: ${detail}` : base
            const status =
              error.statusCode && error.statusCode >= 400 && error.statusCode < 600 ? error.statusCode : 400
            return c.json({ message }, { status })
          }
          const message = error instanceof Error && error.message.trim()
            ? error.message
            : `Failed to run ${input.providerID}/${input.modelID}.`
          return c.json({ message }, { status: 400 })
        }
      },
    )
    .post(
      "/:providerID/connect",
      describeRoute({
        summary: "Connect provider with API key",
        description: "Store provider API credentials, verify them against the live provider, and refresh runtime state.",
        operationId: "provider.connect",
        responses: {
          200: {
            description: "Provider credentials saved and verified",
            content: {
              "application/json": {
                schema: resolver(
                  z.object({
                    verified: z.literal(true),
                    providerID: z.string(),
                    modelID: z.string().optional(),
                  }),
                ),
              },
            },
          },
          ...errors(400),
        },
      }),
      validator(
        "param",
        z.object({
          providerID: z.string().meta({ description: "Provider ID" }),
        }),
      ),
      validator(
        "json",
        z.object({
          key: z.string().min(1).meta({ description: "API key" }),
        }),
      ),
      async (c) => {
        const providerID = c.req.valid("param").providerID
        const { key } = c.req.valid("json")
        const previous = await getStoredAuth(providerID)

        try {
          await Auth.set(providerID, {
            type: "api",
            key,
          })
          await Instance.dispose()
          return c.json(await Provider.verifyConnection(providerID))
        } catch (error) {
          await restoreStoredAuth(providerID, previous)
          await Instance.dispose()
          const message = error instanceof Error && error.message.trim()
            ? error.message
            : `Failed to connect ${providerID}.`
          return c.json({ message }, { status: 400 })
        }
      },
    )
    .post(
      "/:providerID/reconnect",
      describeRoute({
        summary: "Reconnect provider with saved credentials",
        description: "Reconnect a provider using credentials already stored in Forge settings.",
        operationId: "provider.reconnect",
        responses: {
          200: {
            description: "Provider credentials restored and reconnected",
            content: {
              "application/json": {
                schema: resolver(
                  z.object({
                    verified: z.literal(true),
                    providerID: z.string(),
                    modelID: z.string().optional(),
                  }),
                ),
              },
            },
          },
          ...errors(400),
        },
      }),
      validator(
        "param",
        z.object({
          providerID: z.string().meta({ description: "Provider ID" }),
        }),
      ),
      async (c) => {
        const providerID = c.req.valid("param").providerID
        const previous = await getStoredAuth(providerID)

        if (!previous) {
          return c.json({ message: `No saved credentials are available for ${providerID}.` }, { status: 400 })
        }

        try {
          await Auth.set(providerID, previous)
          await Instance.dispose()

          if (previous.type === "api") {
            return c.json(await Provider.verifyConnection(providerID))
          }

          return c.json({
            verified: true as const,
            providerID,
          })
        } catch (error) {
          await restoreStoredAuth(providerID, previous)
          await Instance.dispose()
          const message = error instanceof Error && error.message.trim()
            ? error.message
            : `Failed to reconnect ${providerID}.`
          return c.json({ message }, { status: 400 })
        }
      },
    )
    .get(
      "/auth",
      describeRoute({
        summary: "Get provider auth methods",
        description: "Retrieve available authentication methods for all AI providers.",
        operationId: "provider.auth",
        responses: {
          200: {
            description: "Provider auth methods",
            content: {
              "application/json": {
                schema: resolver(z.record(z.string(), z.array(ProviderAuth.Method))),
              },
            },
          },
        },
      }),
      async (c) => {
        return c.json(await ProviderAuth.methods())
      },
    )
    .post(
      "/:providerID/oauth/authorize",
      describeRoute({
        summary: "OAuth authorize",
        description: "Initiate OAuth authorization for a specific AI provider to get an authorization URL.",
        operationId: "provider.oauth.authorize",
        responses: {
          200: {
            description: "Authorization URL and method",
            content: {
              "application/json": {
                schema: resolver(ProviderAuth.Authorization.optional()),
              },
            },
          },
          ...errors(400),
        },
      }),
      validator(
        "param",
        z.object({
          providerID: z.string().meta({ description: "Provider ID" }),
        }),
      ),
      validator(
        "json",
        z.object({
          method: z.number().meta({ description: "Auth method index" }),
        }),
      ),
      async (c) => {
        const providerID = c.req.valid("param").providerID
        const { method } = c.req.valid("json")
        const result = await ProviderAuth.authorize({
          providerID,
          method,
        })
        return c.json(result)
      },
    )
    .post(
      "/:providerID/oauth/callback",
      describeRoute({
        summary: "OAuth callback",
        description: "Handle the OAuth callback from a provider after user authorization.",
        operationId: "provider.oauth.callback",
        responses: {
          200: {
            description: "OAuth callback processed successfully",
            content: {
              "application/json": {
                schema: resolver(z.boolean()),
              },
            },
          },
          ...errors(400),
        },
      }),
      validator(
        "param",
        z.object({
          providerID: z.string().meta({ description: "Provider ID" }),
        }),
      ),
      validator(
        "json",
        z.object({
          method: z.number().meta({ description: "Auth method index" }),
          code: z.string().optional().meta({ description: "OAuth authorization code" }),
        }),
      ),
      async (c) => {
        const providerID = c.req.valid("param").providerID
        const { method, code } = c.req.valid("json")
        const previous = await getStoredAuth(providerID)

        try {
          await ProviderAuth.callback({
            providerID,
            method,
            code,
          })
          await Instance.dispose()
          await Provider.verifyConnection(providerID)
          return c.json(true)
        } catch (error) {
          await restoreStoredAuth(providerID, previous)
          await Instance.dispose()
          const message = error instanceof Error && error.message.trim()
            ? error.message
            : `Failed to complete provider authentication for ${providerID}.`
          return c.json({ message }, { status: 400 })
        }
      },
    ),
)
