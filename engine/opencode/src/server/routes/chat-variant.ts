// Maps a request `variant` (thinking level) to the model's catalog variant options.
// Missing / "default" / empty / unknown variant returns {} (current behaviour, no error).
export function variantOptions(
  variants: Record<string, Record<string, any>> | undefined,
  variant: string | undefined,
): Record<string, any> {
  const key = (variant ?? "").trim()
  if (!key || key.toLowerCase() === "default" || !variants) return {}
  if (!Object.prototype.hasOwnProperty.call(variants, key)) return {}
  const picked = variants[key]
  return picked && typeof picked === "object" ? picked : {}
}
