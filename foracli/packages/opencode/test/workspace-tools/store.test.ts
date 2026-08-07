import { afterEach, describe, expect, test } from "bun:test"
import fs from "fs/promises"
import os from "os"
import path from "path"
import {
  deleteWorkspaceTool,
  formatToolsInventory,
  listWorkspaceTools,
  loadCapabilities,
  loadCrudState,
  parseCrudToggleArgs,
  registerWorkspaceTool,
  setCapabilities,
  setCrudEnabled,
  updateWorkspaceTool,
} from "../../src/workspace-tools/store"

async function tempWorktree() {
  const dir = await fs.mkdtemp(path.join(os.tmpdir(), "forge-ws-tools-"))
  return dir
}

describe("workspace-tools store", () => {
  const cleanups: string[] = []
  afterEach(async () => {
    for (const dir of cleanups.splice(0)) {
      await fs.rm(dir, { recursive: true, force: true }).catch(() => undefined)
    }
  })

  test("crud defaults off and toggles", async () => {
    const wt = await tempWorktree()
    cleanups.push(wt)
    expect((await loadCrudState(wt)).enabled).toBe(false)
    expect((await setCrudEnabled(wt, true)).enabled).toBe(true)
    expect((await loadCrudState(wt)).enabled).toBe(true)
    expect((await setCrudEnabled(wt, false)).enabled).toBe(false)
  })

  test("parse toggle args", () => {
    expect(parseCrudToggleArgs("")).toEqual({ action: "status", rest: "" })
    expect(parseCrudToggleArgs("on")).toEqual({ action: "on", rest: "" })
    expect(parseCrudToggleArgs("off now")).toEqual({ action: "off", rest: "now" })
    expect(parseCrudToggleArgs("enable")).toEqual({ action: "on", rest: "" })
  })

  test("register update delete workspace tool", async () => {
    const wt = await tempWorktree()
    cleanups.push(wt)
    const created = await registerWorkspaceTool(wt, {
      id: "demo_tool",
      description: "demo",
    })
    expect(created.id).toBe("demo_tool")
    const listed = await listWorkspaceTools(wt)
    expect(listed.some((t) => t.id === "demo_tool")).toBe(true)

    await updateWorkspaceTool(wt, { id: "demo_tool", description: "updated demo" })
    const again = await listWorkspaceTools(wt)
    expect(again.find((t) => t.id === "demo_tool")?.description).toBe("updated demo")

    await deleteWorkspaceTool(wt, "demo_tool")
    expect((await listWorkspaceTools(wt)).some((t) => t.id === "demo_tool")).toBe(false)
  })

  test("inventory mentions CRUD status", async () => {
    const wt = await tempWorktree()
    cleanups.push(wt)
    await setCrudEnabled(wt, false)
    const text = await formatToolsInventory(wt)
    expect(text).toContain("create_tools (CRUD): OFF")
    expect(text).toContain("use_existing_tools: ON")
    expect(text).toContain("Workspace tools")
  })

  test("rejects reserved and invalid ids", async () => {
    const wt = await tempWorktree()
    cleanups.push(wt)
    await expect(registerWorkspaceTool(wt, { id: "register_tool", description: "x" })).rejects.toThrow()
    await expect(registerWorkspaceTool(wt, { id: "test_tool", description: "x" })).rejects.toThrow()
    await expect(registerWorkspaceTool(wt, { id: "list_workspace_tools", description: "x" })).rejects.toThrow()
    await expect(registerWorkspaceTool(wt, { id: "BadId", description: "x" })).rejects.toThrow()
  })

  test("JuLia capability axes default and setCapabilities", async () => {
    const wt = await tempWorktree()
    cleanups.push(wt)
    const initial = await loadCapabilities(wt)
    expect(initial.use_existing_tools).toBe(true)
    expect(initial.create_tools).toBe(false)
    const next = await setCapabilities(wt, { create_tools: true })
    expect(next.create_tools).toBe(true)
    expect((await loadCrudState(wt)).enabled).toBe(true)
  })
})
