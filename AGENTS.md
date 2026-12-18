# Project Rules for AI Coding Agents

> **Cursor:** `.cursorrules` → reference this file; `required_permissions: ["all"]` for git if sandbox blocks `.git`.

**Agents:** shell-capable IDEs only — query DB, run scripts; do not ask users to paste data.

**Scope:** Procedural workflows live in **skills** under [`.skills/_skills/`](.skills/_skills/) (index: [`.skills/_index.md`](.skills/_index.md)). This file is the **spine** — non-negotiable conventions, static reference tables, and pointers. [README.md](README.md) = human quick start + tree.

### LMA version

**`2.14.0`** — bump **MAJOR** for breaking paths, agent-facing contracts, or DB/schema expectations without a clear migration; **MINOR** for additive capability (e.g. new runtime, integration, or skills surface); **PATCH** for fixes and docs-only; keep **README.md** and this heading in sync; prefer non-`x.y.0` patch on intentional release lines.

---

## Skills (agnostic / multi-ecosystem)

This repository uses **Path B** from the bundled skills harness: **portable skills** under [`.skills/`](.skills/) (manifest: [`.skills/_index.md`](.skills/_index.md)), kit vendored at [`.skills-harness/`](.skills-harness/) (git subtree; `skills-harness` remote), **no** tool-specific runtime harness pasted from [`.skills/_harness/*_template.md`](.skills/_harness/) into this tree. Those templates are **reference** for consumers who clone this repo and may run Path A in their own environment.

**Authoring:** Use bundled `skill-template` / `skill-author` and the index when adding skills. Do **not** paste ecosystem harness blocks into this file for this repository. Repo-specific LMA skills are registered in [`.skills/_index.md`](.skills/_index.md) — load the right one by matching user intent to triggers.

**Gate:** Do not create, rename, delete skills under `.skills/_skills/`, change `.skills/_index.md`, or load full `SKILL.md` for skill refactors **unless** the user's task explicitly includes that work. Reading `.skills/_index.md` to describe the system is fine.

---

## Non-negotiables

- **Python:** Always run scripts via `./scripts/py scripts/<name>.py …` from the repo root. See `lma-python-env` skill for venv details.
- **DB path:** `LMA_DB` env var overrides the DB path for every consumer. Without it, `LMA_ROOT` relocates the default `model-data/model-assessor.db` for Python scripts, `migrate-schema.sh`, `query-db.sh`, and `init-db.sh`. Explanatory workflows use `query-db.sh --readonly "SQL"` and do not initialize or migrate missing data.
- **Optional LMO sidecar:** LMA works alone. When [Local Model Orchestrator](https://github.com/Gargoyle-Apps/local-model-orchestrator) is cloned locally, share **absolute paths** (env or gitignored `integrations/lmo/paths.yaml`). LMO may own hardware/software YAML; LMA always owns the model DB. Resolve with `./scripts/py scripts/lma_paths.py`. Mock/dry-run profiles are rejected unless the operator explicitly passes `--allow-mock`, sets `LMA_ALLOW_MOCK=1`, or creates gitignored `integrations/lmo/allow-mock` for that clone. Keep mock YAML untracked and label all derived results simulated. Opted-in mock hardware never pulls or creates Ollama weights: scans record `is_active=1` as a simulated install and do not deploy IDE config to `$HOME`. Contract: [integrations/lmo/lma-lmo-contract.md](integrations/lmo/lma-lmo-contract.md). Skill: `lma-lmo-sidecar`.
- **Queries:** `./scripts/query-db.sh "SQL"` — always pass SQL as a quoted string argument.
- **If DB missing:** `./scripts/init-db.sh`. **If columns/tables missing:** `./scripts/migrate-schema.sh`.
- **Tests:** `./scripts/py -m pytest tests/ -v` from repo root. Add tests for new helpers and ingestion paths. Dev deps: `pip install -r requirements-dev.txt`.
- **Local model scope:** Local assessment, import, inventory, and selection require locally runnable weights. For an Ollama `model:cloud` tag or another hosted-only API, suggest checking [Hugging Face](https://huggingface.co) for local weights when the user wants local inference. The opt-in [Zed and Bedrock integration](integrations/IDE-model-management/zed/bedrock/README.md) configures hosted model access through the IDE provider. Keep hosted provider settings outside the model DB and IDE sweep. Keep AWS profiles and credentials outside the checkout.
- **Model runtimes:** Ollama is primary. On Apple Silicon, prefer an Ollama library `-mlx` tag over the same-size GGUF default when both exist (`runtime` stays `ollama`; see `lma-assess-import-model` `references/ollama-mlx-tags.md`). **MLX LM** (`runtime=mlx`) is a separate optional path for HuggingFace MLX safetensors with no Ollama equivalent. See `lma-mlx-lm` and README § "Model Runtimes: Ollama vs MLX LM."
- **HF Hub discovery:** **REST + MCP hybrid** — `./scripts/py scripts/hf-hub-api.py` for lists/counts/collections; MCP (`hub_repo_details`, `hub_repo_search`, `hf_doc_search`, `hf_whoami`) for drill-down. **Avoid `hf_hub_query`** (hangs/timeouts). See `lma-hf-mcp` skill and [integrations/mcp/hf-hub-api.md](integrations/mcp/hf-hub-api.md).
- **Hardware-aware HF searches:** Use `lma-hf-model-scan` to save a Models query or scan for upgrades against the assessed fleet. Preview with `./scripts/py scripts/hf-hub-api.py scan --show`. Only this discovery workflow can fall back to a stored DB hardware snapshot when the resolver returns a template or no file. The same mock opt-in applies.

---

## Local vs Tracked Files

| Type | Files |
|------|-------|
| **Tracked** | Templates (`*.template.yaml`), `LLM-prompts/`, scripts, `requirements.txt`, `Brewfile` (optional `libpq` via `brew bundle`), `AGENTS.md`, `.skills/` (consumer skills + `_index.md`; `_harness/` symlinked from subtree), `.skills-harness/` (skills-harness git subtree), `integrations/IDE-model-management/`, `integrations/embed-retrieval-stack/` (compose + `embed-retrieval-stack.md` + `versions.lock.yaml` + `.env.example`), `integrations/mcp/` (`huggingface-mcp.md`, `hf-hub-api.md`, `scout/.gitkeep`), `integrations/lmo/` (`lma-lmo-contract.md`, `paths.template.yaml`), `integrations/inference-stacks/` (`profiles.yaml`, `configs/`, `eval/`, `README.md`, `results/.gitkeep`), `tests/`, `requirements-dev.txt` |
| **Gitignored** | `.venv/`, `model-data/*.db` and SQLite sidecars (`*.db-*`), `computer-profile/hardware-profile.yaml`, `computer-profile/software-profile.yaml`, `model-data/assessed-models.md`, `model-data/new-models.yaml`, `model-data/model-lookup.json`, `model-data/modelfile/*` (except `.gitkeep`), `.cursorignore`, `.cursorrules`, `.agents/`, `.continue/`, `.opencode/`, `opencode.json`, `opencode.jsonc`, local config copies (`integrations/IDE-model-management/*/generated/*` except `.gitkeep`, `integrations/IDE-model-management/continue/config.yaml`, `integrations/IDE-model-management/cline/provider-settings.json`, `integrations/IDE-model-management/opencode/opencode.json`, `integrations/IDE-model-management/goose/config.yaml`, `integrations/IDE-model-management/pi/settings.json`, `integrations/IDE-model-management/pi/models.json`, `integrations/IDE-model-management/zed/settings.json`), `integrations/embed-retrieval-stack/out/`, `integrations/mcp/scout/*` (includes `hf-model-scan/` saved searches and revision history, except `.gitkeep`), `integrations/inference-stacks/results/*` (benchmark output, except `.gitkeep`), `integrations/lmo/paths.yaml`, `integrations/lmo/allow-mock`, `ref/`, `.pytest_cache/` |
| **Gitignored AWS setup** | `integrations/IDE-model-management/zed/bedrock/iam-policy.json` (account-specific IAM policy), repo-root `.aws/` (accidental local copies). Store AWS profiles and credentials in the AWS user configuration outside the checkout. |

Create local files from templates: `cp computer-profile/hardware-profile.template.yaml computer-profile/hardware-profile.yaml` (or use setup in `model-assessment-prompt.yaml`). For assessment output: `cp model-data/new-models.template.yaml model-data/new-models.yaml`.

**Repo development vs using the repo:** End-user agents rely on this section matching **`.gitignore`** and the real tree. When you change ignore rules, add generated artifacts, or new local-only paths, update **this table** and **README.md** ("Repo vs Local") together so agents and humans stay aligned.

**Content boundary:** Actual and hypothetical profiles, database contents, installed-model inventories, generated reports, and machine-specific results belong in the local-only paths above. Field guides and simulation reports use `integrations/mcp/scout/`. Shared skills, templates, and references may contain reusable procedures, documented contracts, source-backed public facts, and explicitly labeled synthetic examples, never implicit hardware defaults. Reference-update workflows must not copy local profiles or generated reports into tracked resources. Custom `LMA_DB` locations must also remain ignored and untracked.

**Required review and validation:** For every skill, template, or reference change, inspect the diff for local values or feasibility conclusions promoted into shared guidance. Identify each hardware-specific claim's public source or synthetic purpose; keep profile-derived budgets and verdicts local. Run `./scripts/py scripts/check-local-only.py` alongside `.skills/_harness/check.sh`. The path check rejects tracked files matching active ignore rules (including force-added files) or the documented local-only patterns in that script. It cannot detect copied content in an otherwise valid shared path; content review remains required. Focused field-guide behavior evaluations are documented in `tests/evals/field-guide-context.md`.

---

## Hardware Budget

Resolve the live hardware YAML first (LMO sidecar or local file):

```bash
./scripts/py scripts/lma_paths.py
```

Then read `vram_budget` from the printed `hardware_profile` path (standalone default: `computer-profile/hardware-profile.yaml`).
For an explicitly requested simulation, rerun with `--allow-mock` or rely on this clone's `integrations/lmo/allow-mock` flag; never describe its budget as the current host. Confirm `simulate_installs` in the JSON before treating DB `is_active` as a real Ollama install.

Effective budget ≈ `total_available - os_headroom_gb`.

**Co-run rule:** `(model_vram + concurrency_reserve) < total_available` → can co-run. Heavy Lifters (30–48 GB) run solo.
