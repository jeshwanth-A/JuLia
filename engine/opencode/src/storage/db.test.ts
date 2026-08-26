import { afterEach, describe, expect, test } from "bun:test"
import { mkdtempSync, mkdirSync } from "fs"
import { tmpdir } from "os"
import path from "path"

import { Global } from "../global"
import { Project } from "../project/project"
import { ProjectTable } from "../project/project.sql"
import { Database } from "./db"

describe("Database scoped profile bootstrap", () => {
  afterEach(() => {
    Database.close()
  })

  test("creates the base schema for a fresh profile root", async () => {
    const root = mkdtempSync(path.join(tmpdir(), "opencode-profile-"))
    const workspace = path.join(root, "workspace")
    mkdirSync(workspace, { recursive: true })

    try {
      await Global.Profile.provide(root, async () => {
        const result = await Project.fromDirectory(workspace)
        const projects = Database.use((db) => db.select().from(ProjectTable).all())

        expect(result.project.id).toBeTruthy()
        expect(projects).toHaveLength(1)
        expect(projects[0]?.id).toBe(result.project.id)
      })
    } finally {
      Database.close()
    }
  })
})
