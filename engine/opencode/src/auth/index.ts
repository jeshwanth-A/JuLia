import path from "path"
import { Global } from "../global"
import z from "zod"
import { Filesystem } from "../util/filesystem"

export const OAUTH_DUMMY_KEY = "opencode-oauth-dummy-key"

export namespace Auth {
  const Disconnected = z.object({
    disconnected: z.boolean().optional(),
  })

  export const Oauth = z
    .object({
      type: z.literal("oauth"),
      refresh: z.string(),
      access: z.string(),
      expires: z.number(),
      accountId: z.string().optional(),
      enterpriseUrl: z.string().optional(),
    })
    .merge(Disconnected)
    .meta({ ref: "OAuth" })

  export const Api = z
    .object({
      type: z.literal("api"),
      key: z.string(),
    })
    .merge(Disconnected)
    .meta({ ref: "ApiAuth" })

  export const WellKnown = z
    .object({
      type: z.literal("wellknown"),
      key: z.string(),
      token: z.string(),
    })
    .merge(Disconnected)
    .meta({ ref: "WellKnownAuth" })

  export const Info = z.discriminatedUnion("type", [Oauth, Api, WellKnown]).meta({ ref: "Auth" })
  export type Info = z.infer<typeof Info>

  function filepath() {
    return path.join(Global.Path.data, "auth.json")
  }

  export async function get(providerID: string) {
    const auth = await all()
    return auth[providerID]
  }

  export async function all(options: { includeDisconnected?: boolean } = {}): Promise<Record<string, Info>> {
    const includeDisconnected = options.includeDisconnected ?? false
    const data = await Filesystem.readJson<Record<string, unknown>>(filepath()).catch(() => ({}))
    return Object.entries(data).reduce(
      (acc, [key, value]) => {
        const parsed = Info.safeParse(value)
        if (!parsed.success) return acc
        if (!includeDisconnected && parsed.data.disconnected) {
          return acc
        }
        acc[key] = parsed.data
        return acc
      },
      {} as Record<string, Info>,
    )
  }

  export async function set(key: string, info: Info) {
    const data = await all({ includeDisconnected: true })
    await Filesystem.writeJson(filepath(), { ...data, [key]: { ...info, disconnected: false } }, 0o600)
  }

  export async function remove(key: string) {
    const data = await all({ includeDisconnected: true })
    delete data[key]
    await Filesystem.writeJson(filepath(), data, 0o600)
  }

  export async function disconnect(key: string): Promise<boolean> {
    const data = await all({ includeDisconnected: true })
    const existing = data[key]
    if (!existing) return false

    await Filesystem.writeJson(filepath(), { ...data, [key]: { ...existing, disconnected: true } }, 0o600)
    return true
  }
}
