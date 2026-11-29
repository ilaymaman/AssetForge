# AI providers

| Provider | Status | Kind | Used for |
|---|---|---|---|
| Rule-based planner | ✅ working | offline, no AI | 5 templates (chest, crate, barrel, sword, potion) built from toolkit components |
| Claude Code CLI | ✅ adapter implemented and tested with a fake provider; ⚠️ the real call is untested because the CLI's login was expired | subscription CLI | AI planning: any prop category → a validated model plan |
| Codex CLI, Gemini CLI, Ollama | detection only | subscription CLI / local | – |
| OpenRouter | not configured | paid API | – |

## Claude Code adapter (`assetforge_engine/ai.py`)
The command is `claude -p --output-format json --tools "" --no-session-persistence --json-schema <plan schema> --system-prompt <3D Artist role>`, with the prompt sent on stdin.
- **Authentication:** handled by the CLI's own login. AssetForge never reads, stores or passes credentials. It does not use `--bare`, which would require an API key.
- **Tools:** all disabled. The model can only answer with JSON matching the schema.
- **Validation:** the output is checked against the toolkit registry. On failure, the validator's errors are sent back and the model retries, up to 3 attempts. After that the job fails with the remaining problems listed.
- **Cancel and timeout:** both kill the CLI process. The default timeout is 300 s (`ai_timeout_s` setting).
- **Logs:** prompts and plans are saved in the job folder (`jobs/<id>/ai_prompt_N.md`, `ai_plan_N.json`) for inspection.
- **Connection test:** Settings → AI Providers → Test. It sends one tiny request, and only when you click it.
- **Errors:** an expired login is reported with instructions ("run `claude` and sign in again").

Subscription usage counts toward your Claude plan's limits. AssetForge does not bypass or hide those limits.
