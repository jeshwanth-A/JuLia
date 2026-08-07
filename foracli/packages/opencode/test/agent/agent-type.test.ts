import { describe, expect, test } from "bun:test"
import {
  buildAgentTypePrompt,
  defaultSubagentDepthForAgent,
  helpText,
  isAgentType,
  parseAgentTypeArgs,
  resolveSubagentDepthLimit,
} from "../../src/agent/agent-type"

describe("agent-type", () => {
  test("parses single/multi/super and aliases", () => {
    expect(parseAgentTypeArgs("single")).toEqual({ type: "single", rest: "" })
    expect(parseAgentTypeArgs("multi fix the bug")).toEqual({ type: "multi", rest: "fix the bug" })
    expect(parseAgentTypeArgs("super ship it")).toEqual({ type: "super", rest: "ship it" })
    expect(parseAgentTypeArgs("child do work")).toEqual({ type: "single", rest: "do work" })
    expect(parseAgentTypeArgs("employer split lanes")).toEqual({ type: "multi", rest: "split lanes" })
    expect(parseAgentTypeArgs("owner recursive")).toEqual({ type: "super", rest: "recursive" })
    expect(parseAgentTypeArgs("sm deep")).toEqual({ type: "super", rest: "deep" })
  })

  test("rejects unknown types", () => {
    expect(parseAgentTypeArgs("nope task")).toEqual({ type: undefined, rest: "task" })
    expect(parseAgentTypeArgs("")).toEqual({ type: undefined, rest: "" })
    expect(isAgentType("multi")).toBe(true)
    expect(isAgentType("build")).toBe(false)
  })

  test("build prompt includes hierarchy law and user request", () => {
    const prompt = buildAgentTypePrompt("multi", "implement auth")
    expect(prompt).toContain("ROLE: multi")
    expect(prompt).toContain("implement auth")
    expect(prompt).toContain("children only")
  })

  test("help text documents all three types", () => {
    const text = helpText()
    expect(text).toContain("/agent-type single")
    expect(text).toContain("/agent-type multi")
    expect(text).toContain("/agent-type super")
  })

  test("default depth: multi=1, super=3", () => {
    expect(defaultSubagentDepthForAgent("multi")).toBe(1)
    expect(defaultSubagentDepthForAgent("super")).toBe(3)
    expect(defaultSubagentDepthForAgent("single")).toBe(1)
    expect(defaultSubagentDepthForAgent("build")).toBe(1)
  })

  test("config depth overrides defaults", () => {
    expect(
      resolveSubagentDepthLimit({
        configDepth: 5,
        sessionAgent: "super",
        rootAgent: "super",
      }),
    ).toBe(5)
    expect(
      resolveSubagentDepthLimit({
        configDepth: undefined,
        sessionAgent: "multi",
        rootAgent: "super",
      }),
    ).toBe(3)
  })
})
