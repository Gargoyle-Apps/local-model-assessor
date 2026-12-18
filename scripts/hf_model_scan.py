"""Hardware-scoped query setup and read-only model comparison for hf-hub-api.py."""

from __future__ import annotations

import hashlib
import json
import math
import re
import sqlite3
import tempfile
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit

import yaml

import lma_paths

MODELS = "https://huggingface.co/models"
SORT = {"trending": "trendingScore", "created": "createdAt", "modified": "lastModified",
        "downloads": "downloads", "likes": "likes"}
TAG_FIELDS = ("library", "language", "license", "other")
FIELDS = {"hardware", "pipeline_tag", "apps", "num_parameters", "sort", "search", *TAG_FIELDS}


def read_db():
    resolved = lma_paths.db_path()
    if resolved.source == "missing":
        raise ValueError("No existing LMA database available for this operation")
    return closing(sqlite3.connect(resolved.path.as_uri() + "?mode=ro", uri=True))


def stored_hardware(allow_mock):
    resolved = lma_paths.hardware_profile_path(allow_mock=allow_mock)
    source = resolved.source
    if source in {"template", "missing"}:
        with read_db() as db:
            row = db.execute("SELECT yaml_content FROM hardware_profile WHERE id=1").fetchone()
        if not row or not row[0]:
            raise ValueError("No stored hardware profile. Configure a hardware YAML first.")
        raw, source = row[0], "db-snapshot"
    else:
        raw = resolved.path.read_text(encoding="utf-8")
    try:
        data = yaml.safe_load(raw)
    except yaml.YAMLError:
        raise ValueError("Invalid hardware YAML") from None
    if not isinstance(data, dict):
        raise ValueError("Invalid hardware profile")
    simulated, _ = lma_paths.profile_status(data, source, allow_mock=allow_mock)
    system, budget = data.get("system", {}), data.get("vram_budget", {})
    if not isinstance(system, dict) or not isinstance(budget, dict):
        raise ValueError("Expected system and vram_budget mappings")
    total, reserve = budget.get("total_available"), budget.get("os_headroom_gb")
    # Match known Hub identifiers only. Never send system descriptions to the Hub.
    chips = f"{system.get('gpu', '')} {system.get('cpu', '')}".lower()
    hardware = None
    if re.search(r"\bgb10\b", chips):
        hardware = "gb10"
    elif match := re.search(r"\bapple m[1-5](?: (?:pro|max|ultra))?\b", chips):
        hardware = match.group().replace(" ", "-")
    elif match := re.search(r"\brtx (?:30|40|50)\d0(?: ti)?(?: super)?\b", chips):
        hardware = match.group().replace(" ", "-")

    usable = None
    if total is not None and reserve is not None:
        if (not all(type(v) in (int, float) and math.isfinite(v) for v in (total, reserve))
                or not 0 <= reserve < total):
            raise ValueError("Set positive total_available and valid os_headroom_gb in vram_budget")
        usable = total - reserve
    if not hardware and usable is None:
        raise ValueError("Supply a recognized chip or total_available and os_headroom_gb in vram_budget")

    # Isolate local preferences and revision history across targets and simulations.
    identity = [chips, system.get("unified_ram"), total, reserve, simulated]
    key = hashlib.sha256(json.dumps(identity, default=str).encode()).hexdigest()[:20]
    path = lma_paths.lma_root() / "integrations/mcp/scout/hf-model-scan" / f"{key}.json"
    return {"source": source, "simulated": simulated, "budget_gb": usable,
            "hardware": hardware}, path


def parse_url(url):
    """Only accept a public Models search. Never fetch or persist the input URL."""
    try:
        parts = urlsplit(url)
        pairs = parse_qsl(parts.query, keep_blank_values=True, strict_parsing=True,
                          max_num_fields=20) if parts.query else []
    except ValueError:
        raise ValueError("Malformed Hugging Face Models URL") from None
    if (any(c.isspace() for c in url) or parts.scheme != "https" or parts.netloc != "huggingface.co"
            or parts.path not in {"/models", "/models/"} or parts.fragment):
        raise ValueError("Use a public https://huggingface.co/models URL without credentials")
    filters = {}
    for key, value in pairs:
        if key == "p" and value.isdecimal():
            continue  # Always start at the first page.
        if key not in FIELDS or key in filters:
            raise ValueError("Unsupported or repeated filter. Check the documented Models filters.")
        pattern = r"[\w. +/-]{1,120}" if key == "search" else r"[\w.,:+/-]{1,200}"
        if (not re.fullmatch(pattern, value, re.ASCII) or re.search(r"hf_", value, re.I)
                or not value.strip() or "" in value.split(",")):
            raise ValueError("Invalid filter value. Use public search options only.")
        filters[key] = value
    if filters.get("sort", "trending") not in SORT:
        raise ValueError("Unsupported Hub sort order")
    if "hardware" in filters and not re.fullmatch("[a-z0-9-]+", filters["hardware"]):
        raise ValueError("Select just one Hub hardware target")
    if "," in filters.get("pipeline_tag", ""):
        raise ValueError("Choose one task per search")
    return filters


def query_for(target, url):
    filters = parse_url(url)
    hardware = target["hardware"]
    if hardware:
        if filters.setdefault("hardware", hardware) != hardware:
            raise ValueError("The selected hardware conflicts with the stored profile")
    # Without an identified device, use a rough 8-bit weights-only search ceiling.
    # This is a discovery heuristic, never a local memory-fit verdict.
    bounds = {}
    if "num_parameters" in filters:
        for item in filters["num_parameters"].split(","):
            match = re.fullmatch(r"(min|max):([1-9]\d{0,4})B", item)
            if not match or match[1] in bounds:
                raise ValueError("Use min:NB and/or max:NB for the parameter range")
            bounds[match[1]] = int(match[2])
    if not hardware:
        cap = max(1, math.floor(target["budget_gb"]))
        if bounds.setdefault("max", cap) > cap:
            raise ValueError(f"Keep the parameter maximum at or below {cap}B for this profile")
    if "min" in bounds and "max" in bounds and bounds["min"] >= bounds["max"]:
        raise ValueError("The parameter range is empty for this hardware")
    if bounds:
        filters["num_parameters"] = ",".join(f"{k}:{bounds[k]}B" for k in ("min", "max") if k in bounds)
    filters.setdefault("sort", "trending")
    return filters


def api_query(filters, order, limit):
    params = {key: value for key, value in filters.items() if key not in TAG_FIELDS}
    tags = [filters[key] for key in TAG_FIELDS if key in filters]
    if tags:
        params["filter"] = ",".join(tags)
    params.update(sort=SORT[order], limit=min(limit, 100),
                  expand=["sha", "tags", "pipeline_tag", "createdAt", "lastModified",
                          "downloads", "trendingScore", "gated"])
    return params


def fleet():
    """Read legacy DBs without treating assessed models as installed."""
    with read_db() as db:
        columns = {row[1] for row in db.execute("PRAGMA table_info(models)")}
        has_status = "inventory_status" in columns
        status = "inventory_status" if has_status else "'unknown'"
        rows = db.execute(f"SELECT model_id, url, superseded_by, {status} FROM models")
        known, aliases, current = {}, {}, set()
        for model, url, successor, inventory in rows:
            known.setdefault(model.casefold(), set()).add(model)
            match = re.match(r"https://huggingface\.co/([^/?#]+/[^/?#]+)", url or "")
            if match:
                known.setdefault(match[1].casefold(), set()).add(model)
            if (url or "").startswith("https://ollama.com/library/"):
                aliases.setdefault(model.casefold().replace(":", "-"), set()).add(model)
            if not successor and inventory != "removed":
                current.add(model)
        roles = [dict(role=r, variant=v, model_id=m) for r, v, m in db.execute(
            "SELECT role, variant, model_id FROM role_model ORDER BY role, variant"
        ) if m in current]
    return known, roles, has_status, aliases


def summarize(models, known, aliases, seen):
    groups = {}
    for repo, model in models.items():
        tags = model.get("tags") or []
        # Collapse declared quantizations only. Keep fine-tunes and merges distinct.
        parents = [tag.split(":", 2)[2] for tag in tags if tag.startswith("base_model:quantized:")]
        base = parents[0] if len(parents) == 1 else repo
        group = groups.setdefault(base, {"matches": set(), "possible": set(), "repos": []})
        for name in (base, repo):
            group["matches"].update(known.get(name.casefold(), ()))
            # Ollama tags can omit the active-expert count and packaging suffix.
            slug = name.rsplit("/", 1)[-1].casefold()
            slug = re.sub(r"-(gguf|bf16|fp8|nvfp4)$", "", slug)
            group["possible"].update(aliases.get(re.sub(r"-a\d+b$", "", slug), ()))
        sha = model.get("sha")
        change = "unknown"
        if sha:
            change = "new"
            if repo in seen:
                change = "unchanged" if seen[repo] == sha else "changed"
            seen[repo] = sha
        group["repos"].append({
            "id": repo, "revision": change, "task": model.get("pipeline_tag"),
            "created": model.get("createdAt"), "downloads": model.get("downloads"),
            "gated": model.get("gated"),
            "tags": [t for t in tags if t in {"gguf", "safetensors", "mlx"} or
                     t.startswith(("license:", "base_model:"))],
        })
    return [{"model": base, "db_matches": sorted(group["matches"]),
             "possible_aliases": sorted(group["possible"] - group["matches"]), "repos": group["repos"]}
            for base, group in groups.items()]


def write_state(path, state):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False, encoding="utf-8") as tmp:
        json.dump(state, tmp, indent=2)
        tmp.write("\n")
    Path(tmp.name).replace(path)


def run(args, paginate):
    if not 1 <= args.limit <= 200:
        raise ValueError("Choose a limit between 1 and 200 per sort")
    try:
        target, path = stored_hardware(args.allow_mock)
        state = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        if (not isinstance(state, dict) or not isinstance(state.get("url", ""), str)
                or not isinstance(state.get("seen", {}), dict)):
            raise ValueError("Invalid local scan state")
        url = args.save_url if args.save_url is not None else state.get("url", MODELS)
        filters = query_for(target, url)
        normalized = MODELS + "?" + urlencode(filters, safe=",:")
        result = {"target": target, "url": normalized, "saved": "url" in state,
                  "last_hf_scan": state.get("last_hf_scan")}
        if args.save_url is not None:
            state["url"] = normalized
            write_state(path, state)
            result["saved"] = True
            return result
        if args.show:
            return result
        known, roles, has_status, aliases = fleet()
    except sqlite3.Error as exc:
        raise ValueError(f"Could not read the LMA database: {exc}") from None

    orders = [filters["sort"]]
    if args.also_created and "created" not in orders:
        orders.append("created")
    models = {}
    for order in orders:
        rows = paginate("/models", api_query(filters, order, args.limit),
                        max_pages=math.ceil(args.limit / 100))
        for row in rows[:args.limit]:
            if not isinstance(row, dict) or not isinstance(row.get("id"), str):
                raise ValueError("Invalid Hub model entry")
            models.setdefault(row["id"], row)
    groups = summarize(models, known, aliases, state.setdefault("seen", {}))
    state["last_hf_scan"] = datetime.now(timezone.utc).isoformat()
    write_state(path, state)
    result.update(sorts=orders, scanned_at=state["last_hf_scan"], repositories=len(models),
                  inventory_status_available=has_status, incumbents=roles, groups=groups)
    return result
