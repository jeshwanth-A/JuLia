// JuLia-owned: how POST /provider/chat turns a failure into a status + `{ message }` JSON.
// Forge reads the body text, so every failure answers `{ message }` and says what went wrong.
import { APICallError } from "ai"
import type { MiddlewareHandler } from "hono"

export type ChatFailure = { status: number; message: string }

export type ChatFailureContext = {
  providerID: string
  modelID: string
  timeoutSeconds: number
  timedOut: boolean
  clientAborted: boolean
}

function apiCallDetail(error: APICallError) {
  const body = error.responseBody?.trim()
  if (!body) return ""
  try {
    const parsed = JSON.parse(body)
    const err = parsed?.error ?? parsed
    const parts = [err?.metadata?.raw, err?.metadata?.remedy_hint].filter(
      (v: unknown) => typeof v === "string" && v.trim(),
    )
    return parts.length ? parts.join(" ") : String(err?.message ?? "")
  } catch {
    return body.length > 500 ? `${body.slice(0, 500)}…` : body
  }
}

const BAD_INPUT_ERRORS = new Set([
  "AI_InvalidPromptError",
  "AI_InvalidArgumentError",
  "AI_UnsupportedFunctionalityError",
  "AI_InvalidToolInputError",
])

export function chatFailure(error: unknown, ctx: ChatFailureContext): ChatFailure {
  const target = `${ctx.providerID}/${ctx.modelID}`
  if (ctx.clientAborted) return { status: 499, message: `Client closed the request before ${target} answered.` }
  if (ctx.timedOut) {
    return { status: 504, message: `${target} did not answer within ${ctx.timeoutSeconds}s (request timed out).` }
  }

  const name = typeof (error as { name?: unknown } | null)?.name === "string" ? (error as { name: string }).name : ""
  const own = error instanceof Error && error.message.trim() ? error.message.trim() : ""

  if (name === "ProviderModelNotFoundError") {
    const data = ((error as { data?: { suggestions?: string[] } }).data ?? {}) as { suggestions?: string[] }
    const hint = data.suggestions?.length ? ` Did you mean: ${data.suggestions.join(", ")}?` : ""
    return { status: 404, message: `Unknown provider or model ${target} (ProviderModelNotFoundError).${hint}` }
  }
  if (name === "ProviderInitError") {
    const cause = error instanceof Error && error.cause instanceof Error ? error.cause.message.trim() : ""
    return {
      status: 502,
      message: `Provider ${ctx.providerID} could not start (ProviderInitError)${cause ? `: ${cause}` : "."}`,
    }
  }

  if (APICallError.isInstance(error)) {
    const base = error.message.trim() || `Failed to run ${target}.`
    const detail = apiCallDetail(error)
    const message = detail && !base.includes(detail) ? `${base}: ${detail}` : base
    // No HTTP status means the upstream was unreachable, not that the caller sent a bad request.
    const status = error.statusCode && error.statusCode >= 400 && error.statusCode < 600 ? error.statusCode : 502
    return { status, message }
  }

  if (BAD_INPUT_ERRORS.has(name)) return { status: 400, message: own || `Invalid chat request for ${target}.` }
  return { status: 500, message: own || `Failed to run ${target}.` }
}

/** 400 `{ message }` for a body that is not JSON, before the schema validator sees it. */
export const rejectMalformedJson: MiddlewareHandler = async (c, next) => {
  if (/^application\/([a-z0-9.+-]+\+)?json/i.test(c.req.header("content-type") ?? "")) {
    try {
      await c.req.json() // cached by Hono; the validator reuses it
    } catch {
      return c.json({ message: "Request body is not valid JSON." }, 400)
    }
  }
  await next()
}

/** Validator hook: a schema miss answers `{ message, error }` like every other chat failure. */
export const invalidRequestHook = (
  result: { success: boolean; error?: ReadonlyArray<{ message?: string; path?: ReadonlyArray<unknown> }> },
  c: { json: (body: unknown, status: 400) => Response },
) => {
  if (result.success) return
  const issues = result.error ?? []
  const detail = issues
    .map((issue) => {
      const path = (issue.path ?? []).map((p) => (typeof p === "object" && p && "key" in p ? (p as { key: unknown }).key : p)).join(".")
      return path ? `${path}: ${issue.message}` : String(issue.message ?? "")
    })
    .join("; ")
  return c.json({ message: `Invalid chat request${detail ? `: ${detail}` : "."}`, error: issues }, 400)
}

/** One signal for the upstream call: aborts on timeout or when the HTTP client goes away. */
export function chatAbortSignal(timeoutMs: number, clientSignal?: AbortSignal) {
  const timeout = AbortSignal.timeout(timeoutMs)
  const signal = clientSignal ? AbortSignal.any([timeout, clientSignal]) : timeout
  return { signal, timedOut: () => timeout.aborted, clientAborted: () => !!clientSignal?.aborted && !timeout.aborted }
}
