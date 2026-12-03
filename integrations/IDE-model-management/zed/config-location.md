# Config location

**Docs:** [Zed LLM providers](https://zed.dev/docs/ai/llm-providers), [Agent settings](https://zed.dev/docs/ai/agent-settings)

**Config format:** JSON (`settings.json`)

**Locations:**
- `~/.config/zed/settings.json` — global (user preferences)
- `.zed/settings.json` — project-level overrides

**Ollama config:** Under `language_models.ollama` in `settings.json`. Zed auto-discovers pulled Ollama models, or you can list them explicitly with `available_models`.

**Bedrock config.** Add `language_models.bedrock` to user settings. The setup guide covers a named AWS profile, scoped IAM policy, and a template with both providers. [Zed and Bedrock setup](bedrock/README.md)

**Per-model options:** `name`, `display_name`, `max_tokens` (context), `keep_alive`, `supports_tools`, `supports_thinking`, `supports_images`.

**To keep an untracked local copy in this repo folder:**
```bash
cp ~/.config/zed/settings.json integrations/IDE-model-management/zed/settings.json
```
