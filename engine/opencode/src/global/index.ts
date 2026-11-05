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
  // Not Global.Path.home: this runs at module load, before the Global namespace below is initialised.
  return path.join(process.env.OPENCODE_TEST_HOME || os.homedir(), ...fallbackParts)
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

/**
 * Bun on Windows can throw EEXIST for recursive mkdir when the target
 * directory already exists (especially with ReadOnly directory attrs).
 * Node's recursive mkdir treats that as success; mirror that here.
 */
async function ensureDir(dir: string) {
  try {
    await fs.mkdir(dir, { recursive: true })
  } catch (error) {
    const code = (error as NodeJS.ErrnoException | undefined)?.code
    if (code === "EEXIST") {
      const stat = await fs.stat(dir).catch(() => null)
      if (stat?.isDirectory()) return
    }
    throw error
  }
}

async function ensureProfileRoot(root: string) {
  // Sequential on purpose: parallel recursive mkdir races on Windows/Bun.
  await ensureDir(path.join(root, "state", app))
  await ensureDir(path.join(root, "settings", app))
  await ensureDir(path.join(root, "cache", app))
  await ensureDir(path.join(root, "state", app, "log"))
  await ensureDir(path.join(root, "state", app, "bin"))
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

// Sequential ensureDir avoids Windows/Bun EEXIST races on existing profile dirs.
await ensureDir(Global.Path.data)
await ensureDir(Global.Path.config)
await ensureDir(Global.Path.state)
await ensureDir(Global.Path.log)
await ensureDir(Global.Path.bin)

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
