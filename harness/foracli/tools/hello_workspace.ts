import { tool } from "@opencode-ai/plugin"

export default tool({
  description: "Sample workspace tool for forgeforacli. Echoes optional input.",
  args: {
    input: tool.schema.string().describe("Optional message to echo").optional(),
  },
  async execute(args) {
    return `hello_workspace: ${args.input ?? "ok"}`
  },
})
