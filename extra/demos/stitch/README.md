# Stitch MCP Fix + Export Notes

This folder contains Stitch-generated HTML screens exported locally for JuLia.

## Working project

- Project: `8676713721087375232` (`JuLia V2 App Interface`)

## Root cause we fixed

The local Stitch CLI environment was authenticated, but not fully configured for a usable GCP project context.

- No active project was set in the Stitch gcloud config.
- Stitch API was not enabled on the selected project.
- ADC quota project was not set.

After fixing those, Stitch operations became healthy (`doctor` passed), and screen generation/editing worked.

## Commands used to fix

```bash
CLOUDSDK_CONFIG="C:/Users/jeshw/.stitch-mcp/config" "C:/Users/jeshw/.stitch-mcp/google-cloud-sdk/bin/gcloud.cmd" services enable stitch.googleapis.com --project gen-lang-client-0727325694
CLOUDSDK_CONFIG="C:/Users/jeshw/.stitch-mcp/config" "C:/Users/jeshw/.stitch-mcp/google-cloud-sdk/bin/gcloud.cmd" config set project gen-lang-client-0727325694
CLOUDSDK_CONFIG="C:/Users/jeshw/.stitch-mcp/config" "C:/Users/jeshw/.stitch-mcp/google-cloud-sdk/bin/gcloud.cmd" auth application-default set-quota-project gen-lang-client-0727325694
npx @_davideast/stitch-mcp doctor --verbose
```

## Generated screens exported here

- `julia-ai-desktop-home.html` (screen `b2bd328baebf42d29f41745f07bb2f00`)
- `julia-ai-assistant.html` (screen `42a335293db34794bdc6d913952a895c`)
- `julia-ai-split-view.html` (screen `0021f0792f7c4d07b445e0086c8a4bc2`)
- `julia-ai-glassmorphism.html` (screen `33d3a2e363bc4932b9ba9fbda25bf541`)
- `julia-ai-mobile-home.html` (screen `51bac9e4cc184c84b2f05f081df74a6f`)

Open `index.html` in this folder to browse them.

## Reliable flow that worked

1. Generate the first screen as `MOBILE` with `GEMINI_3_FLASH` and concise prompt.
2. Use `edit_screens` to evolve into desktop layouts/variants.
3. Export HTML from each `htmlCode.downloadUrl` into local files.

Direct desktop `generate_screen_from_text` was still intermittent and could time out, while edit-based desktop conversion succeeded consistently.
