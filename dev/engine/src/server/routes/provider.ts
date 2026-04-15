import { Hono } from "hono"
import { describeRoute, validator, resolver } from "hono-openapi"
import z from "zod"
import { Auth } from "../../auth"
import { Config } from "../../config/config"
import { Provider } from "../../provider/provider"
import { ModelsDev } from "../../provider/models"
import { ProviderAuth } from "../../provider/auth"
import { mapValues } from "remeda"
import { errors } from "../error"
import { lazy } from "../../util/lazy"
import { Instance } from "../../project/instance"

const ProviderDirectoryItem = Provider.Info.extend({
  disconnected: z.boolean().optional(),
})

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
