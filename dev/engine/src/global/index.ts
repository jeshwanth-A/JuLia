import fs from "fs/promises"
import path from "path"
import os from "os"
import { fileURLToPath } from "url"
import { Context } from "../util/context"
import { Filesystem } from "../util/filesystem"

const app = "opencode"
const sourceDir = path.dirname(fileURLToPath(import.meta.url))
const projectRoot = path.resolve(sourceDir, "../../../..")
const localProfileRoot = path.join(projectRoot, "user", "profiles", "local")
const localProfileAvailable = await fs
  .stat(path.join(localProfileRoot, "state"))
  .then((entry) => entry.isDirectory())
  .catch(() => false)

function xdgPath(envKey: string, fallbackParts: string[]) {
  const explicit = process.env[envKey]
  if (explicit && explicit.trim()) {
    return explicit.trim()
  }
  return path.join(Global.Path.home, ...fallbackParts)
}

const defaultData = localProfileAvailable
  ? path.join(localProfileRoot, "state", app)
  : path.join(xdgPath("XDG_DATA_HOME", [".local", "share"]), app)
const defaultCache = localProfileAvailable
  ? path.join(localProfileRoot, "cache", app)
  : path.join(xdgPath("XDG_CACHE_HOME", [".cache"]), app)
const defaultConfig = localProfileAvailable
  ? path.join(localProfileRoot, "settings", app)
  : path.join(xdgPath("XDG_CONFIG_HOME", [".config"]), app)
const defaultState = localProfileAvailable
  ? path.join(localProfileRoot, "state", app)
  : path.join(xdgPath("XDG_STATE_HOME", [".local", "state"]), app)
const profileRootContext = Context.create<string>("global.profileRoot")

function currentProfileRoot() {
  try {
    const root = profileRootContext.use().trim()
    return root || undefined
  } catch (e) {
    if (e instanceof Context.NotFound) return undefined
    throw e
  }
}

async function ensureProfileRoot(root: string) {
  await Promise.all([
    fs.mkdir(path.join(root, "state", app), { recursive: true }),
    fs.mkdir(path.join(root, "settings", app), { recursive: true }),
    fs.mkdir(path.join(root, "cache", app), { recursive: true }),
    fs.mkdir(path.join(root, "state", app, "log"), { recursive: true }),
    fs.mkdir(path.join(root, "state", app, "bin"), { recursive: true }),
  ])
}

export namespace Global {
  export const Path = {
    // Allow override via OPENCODE_TEST_HOME for test isolation
    get home() {
      return process.env.OPENCODE_TEST_HOME || os.homedir()
    },
    get data() {
      const root = currentProfileRoot()
      return root ? path.join(root, "state", app) : defaultData
    },
    get bin() {
      return path.join(Global.Path.data, "bin")
    },
    get log() {
      return path.join(Global.Path.data, "log")
    },
    get cache() {
      const root = currentProfileRoot()
      return root ? path.join(root, "cache", app) : defaultCache
    },
    get config() {
      const root = currentProfileRoot()
      return root ? path.join(root, "settings", app) : defaultConfig
    },
    get state() {
      const root = currentProfileRoot()
      return root ? path.join(root, "state", app) : defaultState
    },
  }

  export namespace Profile {
    export function current() {
      return currentProfileRoot()
    }

    export async function provide<R>(root: string, fn: () => R | Promise<R>): Promise<R> {
      const resolved = path.resolve(root)
      await ensureProfileRoot(resolved)
      return profileRootContext.provide(resolved, fn)
    }
  }
}

await Promise.all([
  fs.mkdir(Global.Path.data, { recursive: true }),
  fs.mkdir(Global.Path.config, { recursive: true }),
  fs.mkdir(Global.Path.state, { recursive: true }),
  fs.mkdir(Global.Path.log, { recursive: true }),
  fs.mkdir(Global.Path.bin, { recursive: true }),
])

const CACHE_VERSION = "21"

const version = await Filesystem.readText(path.join(Global.Path.cache, "version")).catch(() => "0")

if (version !== CACHE_VERSION) {
  try {
    const contents = await fs.readdir(Global.Path.cache)
    await Promise.all(
      contents.map((item) =>
        fs.rm(path.join(Global.Path.cache, item), {
          recursive: true,
          force: true,
        }),
      ),
    )
  } catch (e) {}
  await Filesystem.write(path.join(Global.Path.cache, "version"), CACHE_VERSION)
}
