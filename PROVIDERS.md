# AI providers

Every provider implements one interface (`assetforge_engine/providers.py`):
`structured(system, prompt, schema, cwd, timeout, cancel) -> (json, meta)`. The AI planner (`ai.py`) works with any of them.
Plans are always validated against the toolkit registry, with validator-feedback retries (up to 3 attempts).

| Provider | Kind | How it's called | Structured output | Status on the dev PC |
|---|---|---|---|---|
| **Claude Code CLI** (`claude`) | Subscription CLI | `claude -p --output-format json --tools "" --no-session-persistence --json-schema … --system-prompt …`, prompt on stdin | Native (`--json-schema`) | ✅ Installed and signed in (2.1.x). Used for the real acceptance run (`docs/acceptance/REPORT.md`). |
| **Antigravity CLI** (`agy`), Google's successor to Gemini CLI since June 2026 | Subscription CLI | Request written to `ASSET_REQUEST.md` in the job folder (agy ignores stdin, and Windows limits command-line length); `agy --output-format json --json-schema <file> --sandbox --disable-slash-commands --print-timeout Ns -p="Read the file…"` | Native (`structured_output`) | ✅ **Real end-to-end verified.** A lantern plan (25 parts) passed validation on the first attempt and built at 15/15 checks. |
| **OpenAI Codex CLI** (`codex`) | Subscription CLI | `codex exec --sandbox read-only --skip-git-repo-check --output-schema <file> -o <file> [--model m] -`, prompt on stdin | Native (`--output-schema`, strict schema) | Not installed. Command line asserted in tests against the docs. |
| **Gemini CLI (legacy)** (`gemini`) | Subscription CLI | Request file + `gemini --output-format json [-m m] -p "Read ASSET_REQUEST.md…"`, then parses `response` | None, so the schema is embedded in the prompt | Not installed. Tests use mocks. |
| **OpenRouter** | Paid API | `POST https://openrouter.ai/api/v1/chat/completions` with `response_format: {type: json_schema, json_schema: {name, strict: true, schema}}` and `provider.require_parameters` | Native (strict) | No key configured. Request body asserted in tests. |
| **Ollama** | Local | `POST {base}/api/chat` with `format: <schema>` and `stream: false`; models listed from `/api/tags` | Native (grammar) | Not running. Request body asserted in tests. |
| Rule-based | Offline, no AI | Templates | – | ✅ |

## Schemas
- **Loose schema** (Claude Code): `params` and `array` are free-form JSON objects.
- **Strict schema** (Codex, Antigravity, Gemini, OpenRouter, Ollama): every object has `additionalProperties: false`, every field is required, nullable fields use `["type","null"]`, and op parameters travel as `params_json` / `array_json` strings. This satisfies OpenAI-style strict structured outputs and Gemini/Ollama grammars. `normalize_output()` converts both shapes into the registry's plan format and reports bad JSON back to the model.

## Configuration (Settings → AI Providers)
- **Model:** pick one from the provider's model list. Lists come from `agy models`, the OpenRouter `/models` endpoint, Ollama `/api/tags`, and the Claude aliases. You can also type a model name.
- **API keys (OpenRouter):** encrypted with **Windows DPAPI** (current-user scope) and stored in the engine database. They are never returned by the API, never logged and never put in prompts. The UI only shows "Key saved".
- **Ollama base URL:** default `http://127.0.0.1:11434`.
- **Test:** a user-triggered request with one tiny structured reply. It uses your subscription or API credit.
- **Sign-in:** subscription CLIs use their own sign-in. AssetForge never reads, copies or stores CLI credentials. Errors that look like auth problems tell you which CLI to sign in to.
- **Detection:** results (CLI version, Ollama reachability) are cached for 5 minutes and 15 seconds respectively, and warmed in the background when the engine starts. Endpoints answer in under 0.1 s.

## Not built yet
- Image-generation providers for the Concept stage. The stage reports "skipped" and never shows a fake concept image.
- A per-stage provider choice in the Studio. Agents can already override provider and model per role (Agents page), and workflows choose one per node.
