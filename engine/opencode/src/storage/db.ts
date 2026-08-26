import { Database as BunSqliteDatabase } from "bun:sqlite"
import { drizzle, type SQLiteBunDatabase } from "drizzle-orm/bun-sqlite"
import { migrate } from "drizzle-orm/bun-sqlite/migrator"
import { type SQLiteTransaction } from "drizzle-orm/sqlite-core"
export * from "drizzle-orm"
import { Context } from "../util/context"
import { Global } from "../global"
import { Log } from "../util/log"
import { NamedError } from "@opencode-ai/util/error"
import z from "zod"
import path from "path"
import { readFileSync, readdirSync, existsSync } from "fs"
import * as schema from "./schema"

declare const OPENCODE_MIGRATIONS: { sql: string; timestamp: number }[] | undefined

export const NotFoundError = NamedError.create(
  "NotFoundError",
  z.object({
    message: z.string(),
  }),
)

const log = Log.create({ service: "db" })

export namespace Database {
  export const Path = path.join(Global.Path.data, "opencode.db")
  type Schema = typeof schema
  export type Transaction = SQLiteTransaction<"sync", void, Schema>

  type Client = SQLiteBunDatabase<Schema>

  type Journal = { sql: string; timestamp: number }[]

  const clients = new Map<string, { sqlite: BunSqliteDatabase; db: Client }>()

  function time(tag: string) {
    const match = /^(\d{4})(\d{2})(\d{2})(\d{2})(\d{2})(\d{2})/.exec(tag)
    if (!match) return 0
    return Date.UTC(
      Number(match[1]),
      Number(match[2]) - 1,
      Number(match[3]),
      Number(match[4]),
      Number(match[5]),
      Number(match[6]),
    )
  }

  function migrations(dir: string): Journal {
    if (!existsSync(dir)) return []
    const dirs = readdirSync(dir, { withFileTypes: true })
      .filter((entry) => entry.isDirectory())
      .map((entry) => entry.name)

    const sql = dirs
      .map((name) => {
        const file = path.join(dir, name, "migration.sql")
        if (!existsSync(file)) return
        return {
          sql: readFileSync(file, "utf-8"),
          timestamp: time(name),
        }
      })
      .filter(Boolean) as Journal

    return sql.sort((a, b) => a.timestamp - b.timestamp)
  }

  function ensureBaseSchema(sqlite: BunSqliteDatabase) {
    sqlite.exec(`
      CREATE TABLE IF NOT EXISTS project (
        id text PRIMARY KEY NOT NULL,
        worktree text NOT NULL,
        vcs text,
        name text,
        icon_url text,
        icon_color text,
        time_created integer NOT NULL DEFAULT (cast(strftime('%s','now') as integer) * 1000),
        time_updated integer NOT NULL DEFAULT (cast(strftime('%s','now') as integer) * 1000),
        time_initialized integer,
        sandboxes text NOT NULL DEFAULT '[]',
        commands text
      );

      CREATE TABLE IF NOT EXISTS control_account (
        email text NOT NULL,
        url text NOT NULL,
        access_token text NOT NULL,
        refresh_token text NOT NULL,
        token_expiry integer,
        active integer NOT NULL DEFAULT 0,
        time_created integer NOT NULL DEFAULT (cast(strftime('%s','now') as integer) * 1000),
        time_updated integer NOT NULL DEFAULT (cast(strftime('%s','now') as integer) * 1000),
        PRIMARY KEY (email, url)
      );

      CREATE TABLE IF NOT EXISTS session (
        id text PRIMARY KEY NOT NULL,
        project_id text NOT NULL REFERENCES project(id) ON DELETE cascade,
        parent_id text,
        slug text NOT NULL,
        directory text NOT NULL,
        title text NOT NULL,
        version text NOT NULL,
        share_url text,
        summary_additions integer,
        summary_deletions integer,
        summary_files integer,
        summary_diffs text,
        revert text,
        permission text,
        time_created integer NOT NULL DEFAULT (cast(strftime('%s','now') as integer) * 1000),
        time_updated integer NOT NULL DEFAULT (cast(strftime('%s','now') as integer) * 1000),
        time_compacting integer,
        time_archived integer
      );

      CREATE INDEX IF NOT EXISTS session_project_idx ON session(project_id);
      CREATE INDEX IF NOT EXISTS session_parent_idx ON session(parent_id);

      CREATE TABLE IF NOT EXISTS message (
        id text PRIMARY KEY NOT NULL,
        session_id text NOT NULL REFERENCES session(id) ON DELETE cascade,
        time_created integer NOT NULL DEFAULT (cast(strftime('%s','now') as integer) * 1000),
        time_updated integer NOT NULL DEFAULT (cast(strftime('%s','now') as integer) * 1000),
        data text NOT NULL
      );

      CREATE INDEX IF NOT EXISTS message_session_idx ON message(session_id);

      CREATE TABLE IF NOT EXISTS part (
        id text PRIMARY KEY NOT NULL,
        message_id text NOT NULL REFERENCES message(id) ON DELETE cascade,
        session_id text NOT NULL,
        time_created integer NOT NULL DEFAULT (cast(strftime('%s','now') as integer) * 1000),
        time_updated integer NOT NULL DEFAULT (cast(strftime('%s','now') as integer) * 1000),
        data text NOT NULL
      );

      CREATE INDEX IF NOT EXISTS part_message_idx ON part(message_id);
      CREATE INDEX IF NOT EXISTS part_session_idx ON part(session_id);

      CREATE TABLE IF NOT EXISTS todo (
        session_id text NOT NULL REFERENCES session(id) ON DELETE cascade,
        content text NOT NULL,
        status text NOT NULL,
        priority text NOT NULL,
        position integer NOT NULL,
        time_created integer NOT NULL DEFAULT (cast(strftime('%s','now') as integer) * 1000),
        time_updated integer NOT NULL DEFAULT (cast(strftime('%s','now') as integer) * 1000),
        PRIMARY KEY (session_id, position)
      );

      CREATE INDEX IF NOT EXISTS todo_session_idx ON todo(session_id);

      CREATE TABLE IF NOT EXISTS permission (
        project_id text PRIMARY KEY NOT NULL REFERENCES project(id) ON DELETE cascade,
        time_created integer NOT NULL DEFAULT (cast(strftime('%s','now') as integer) * 1000),
        time_updated integer NOT NULL DEFAULT (cast(strftime('%s','now') as integer) * 1000),
        data text NOT NULL
      );

      CREATE TABLE IF NOT EXISTS session_share (
        session_id text PRIMARY KEY NOT NULL REFERENCES session(id) ON DELETE cascade,
        id text NOT NULL,
        secret text NOT NULL,
        url text NOT NULL,
        time_created integer NOT NULL DEFAULT (cast(strftime('%s','now') as integer) * 1000),
        time_updated integer NOT NULL DEFAULT (cast(strftime('%s','now') as integer) * 1000)
      );
    `)
  }

  function openClient(dbPath: string) {
    log.info("opening database", { path: dbPath })

    const sqlite = new BunSqliteDatabase(dbPath)

    sqlite.exec("PRAGMA journal_mode = WAL")
    sqlite.exec("PRAGMA synchronous = NORMAL")
    sqlite.exec("PRAGMA busy_timeout = 5000")
    sqlite.exec("PRAGMA cache_size = -64000")
    sqlite.exec("PRAGMA foreign_keys = ON")
    sqlite.exec("PRAGMA wal_checkpoint(PASSIVE)")

    const db = drizzle({ client: sqlite, schema })

    // Apply schema migrations
    const entries =
      typeof OPENCODE_MIGRATIONS !== "undefined"
        ? OPENCODE_MIGRATIONS
        : migrations(path.join(import.meta.dirname, "../../migration"))
    if (entries.length > 0) {
      log.info("applying migrations", {
        count: entries.length,
        mode: typeof OPENCODE_MIGRATIONS !== "undefined" ? "bundled" : "dev",
      })
      migrate(db, entries)
    }
    ensureBaseSchema(sqlite)

    return { sqlite, db }
  }

  export const Client = Object.assign(
    () => {
      const dbPath = path.join(Global.Path.data, "opencode.db")
      let entry = clients.get(dbPath)
      if (!entry) {
        entry = openClient(dbPath)
        clients.set(dbPath, entry)
      }
      return entry.db
    },
    {
      reset() {
        for (const entry of clients.values()) {
          entry.sqlite.close()
        }
        clients.clear()
      },
    },
  )

  export function close() {
    Client.reset()
  }

  export type TxOrDb = Transaction | Client

  const ctx = Context.create<{
    tx: TxOrDb
    effects: (() => void | Promise<void>)[]
  }>("database")

  export function use<T>(callback: (trx: TxOrDb) => T): T {
    try {
      return callback(ctx.use().tx)
    } catch (err) {
      if (err instanceof Context.NotFound) {
        const effects: (() => void | Promise<void>)[] = []
        const result = ctx.provide({ effects, tx: Client() }, () => callback(Client()))
        for (const effect of effects) effect()
        return result
      }
      throw err
    }
  }

  export function effect(fn: () => any | Promise<any>) {
    try {
      ctx.use().effects.push(fn)
    } catch {
      fn()
    }
  }

  export function transaction<T>(callback: (tx: TxOrDb) => T): T {
    try {
      return callback(ctx.use().tx)
    } catch (err) {
      if (err instanceof Context.NotFound) {
        const effects: (() => void | Promise<void>)[] = []
        const result = Client().transaction((tx) => {
          return ctx.provide({ tx, effects }, () => callback(tx))
        })
        for (const effect of effects) effect()
        return result
      }
      throw err
    }
  }
}
