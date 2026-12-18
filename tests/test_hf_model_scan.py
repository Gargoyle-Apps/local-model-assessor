"""Synthetic hardware and Hub responses for the local search workflow."""

import argparse
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from urllib.parse import parse_qs, urlsplit

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import hf_model_scan as scan  # noqa: E402
import lma_paths  # noqa: E402


def profile(gpu="Synthetic GPU", total=23):
    return f"system:\n  gpu: {gpu}\nvram_budget:\n  total_available: {total}\n  os_headroom_gb: 4\n"


@pytest.fixture
def local(tmp_path, monkeypatch):
    monkeypatch.setenv("LMA_ROOT", str(tmp_path))
    for key in ("LMO_ROOT", "LMA_HARDWARE_PROFILE", "LMA_DB"):
        monkeypatch.delenv(key, raising=False)
    folder = tmp_path / "computer-profile"
    folder.mkdir()
    (folder / "hardware-profile.template.yaml").write_text(profile("GB10"))
    path = folder / "hardware-profile.yaml"
    path.write_text(profile())
    (tmp_path / "model-data").mkdir()
    return path


def database(snapshot=None, legacy=False):
    path = lma_paths.db_path().path
    with sqlite3.connect(path) as db:
        db.executescript((ROOT / "scripts/schema.sql").read_text())
        if snapshot:
            db.execute("INSERT INTO hardware_profile(id,yaml_content) VALUES (1,?)", (snapshot,))
        db.execute("""INSERT INTO models (model_id, url, vram, ctx, class, tps, install)
                      VALUES ('local:tag','https://huggingface.co/org/base/tree/main',5,4096,'test',1,'')""")
        db.execute("INSERT INTO role_model(role,variant,model_id) VALUES ('coding','primary','local:tag')")
        if legacy:
            db.execute("DROP INDEX idx_models_inventory_status")
            db.execute("ALTER TABLE models DROP COLUMN inventory_status")
    return path


def run(fetch=None, **kwargs):
    opts = dict(show=False, save_url=None, limit=30, allow_mock=None, also_created=False)
    opts.update(kwargs)
    return scan.run(argparse.Namespace(**opts), fetch)


def params(result):
    return parse_qs(urlsplit(result["url"]).query)


def test_query_setup_cli_and_hardware_switch(local):
    local.write_text(profile("NVIDIA Blackwell (GB10)"))
    command = ["./scripts/py", "scripts/hf-hub-api.py", "scan"]
    preview = json.loads(subprocess.check_output(command + ["--show"], cwd=ROOT))
    assert preview["url"] == scan.MODELS + "?hardware=gb10&sort=trending"
    assert not preview["saved"]
    assert not scan.stored_hardware(None)[1].exists()
    url = scan.MODELS + "?p=3&pipeline_tag=image-text-to-text&library=gguf&sort=created"
    saved = json.loads(subprocess.check_output(command + ["--save-url", url], cwd=ROOT))
    assert params(saved) == {"hardware": ["gb10"], "pipeline_tag": ["image-text-to-text"],
                             "library": ["gguf"], "sort": ["created"]}
    assert run(show=True) == saved
    local.write_text(profile("Apple M4 Pro"))
    other = run(show=True)
    assert not other["saved"] and params(other)["hardware"] == ["apple-m4-pro"]
    local.write_text(profile("NVIDIA Blackwell (GB10)"))
    assert run(show=True) == saved
    assert not lma_paths.db_path().path.exists()


def test_memory_fallback_and_user_limit(local):
    assert params(run(show=True)) == {"num_parameters": ["max:19B"], "sort": ["trending"]}
    assert params(run(save_url=scan.MODELS + "?num_parameters=min:6B"))["num_parameters"] == ["min:6B,max:19B"]
    url = scan.MODELS + "?num_parameters=max%3A12B&apps=llama.cpp&sort=likes"
    assert run(save_url=url) == run(show=True)
    with pytest.raises(ValueError, match="maximum"):
        run(save_url=scan.MODELS + "?num_parameters=max:32B")
    local.write_text(profile(total=3))
    with pytest.raises(ValueError, match="vram_budget"):
        run(show=True)


@pytest.mark.parametrize("bad", [
    "http://huggingface.co/models", "https://huggingface.co.invalid/models",
    "https://example@huggingface.co/models", "https://huggingface.co/org/repo",
    scan.MODELS + "?token=placeholder", scan.MODELS + "?sort=other",
    scan.MODELS + "?hardware=apple-m4-pro", scan.MODELS + "?hardware=gb10,rtx-4090",
    scan.MODELS + "?sort=created&sort=likes", scan.MODELS + "?search=hf_placeholder",
    scan.MODELS + "?num_parameters=max:8B,min:9B", scan.MODELS + "?pipeline_tag=a,b",
    scan.MODELS + "?apps=%0A", scan.MODELS + "#fragment",
])
def test_invalid_url_does_not_replace_saved_query(local, bad):
    local.write_text(profile("GB10"))
    saved = run(save_url=scan.MODELS + "?sort=likes")
    with pytest.raises(ValueError):
        run(save_url=bad)
    assert run(show=True) == saved


def test_resolution_and_simulation_policy(local, monkeypatch):
    database("profile:\n  mode: dry_run\n" + profile("GB10"))
    assert run(show=True)["target"]["source"] == "local"
    local.unlink()
    with pytest.raises(lma_paths.PathResolutionError, match="opt-in"):
        run(show=True)
    result = run(show=True, allow_mock=True)
    assert result["target"] == {"hardware": "gb10", "source": "db-snapshot",
                                "simulated": True, "budget_gb": 19}
    monkeypatch.setenv("LMA_HARDWARE_PROFILE", str(local))
    with pytest.raises(lma_paths.PathResolutionError, match="LMA_HARDWARE_PROFILE"):
        run(show=True, allow_mock=True)
    local.write_text("profile:\n  physical_hardware_present: false\n" + profile("GB10"))
    with pytest.raises(lma_paths.PathResolutionError, match="opt-in"):
        run(show=True)
    assert run(show=True, allow_mock=True)["target"]["source"] == "env"


def test_template_cannot_supply_hardware_or_override_explicit_db(local, monkeypatch):
    local.unlink()
    with pytest.raises(ValueError, match="No existing LMA database"):
        run(show=True)
    assert not lma_paths.db_path().path.exists()
    database()
    with pytest.raises(ValueError, match="No stored"):
        run(show=True)
    monkeypatch.setenv("LMA_DB", str(local.parent / "missing.db"))
    with pytest.raises(lma_paths.PathResolutionError, match="LMA_DB"):
        run(show=True)


def test_hardware_only_query_and_unconfirmed_ollama_alias(local):
    local.write_text("system: {gpu: GB10}\n")
    assert run(show=True)["target"]["budget_gb"] is None
    with sqlite3.connect(database()) as db:
        db.execute("""INSERT INTO models (model_id, url, vram, ctx, class, tps, install)
                      VALUES ('test:9b','https://ollama.com/library/test',5,4096,'test',1,'')""")
    results = run(lambda *args, **kwargs: [{"id": "org/Test-9B-A2B-GGUF"}])
    assert results["groups"][0]["possible_aliases"] == ["test:9b"]
    assert results["groups"][0]["db_matches"] == []
    local.write_text("system: {gpu: unknown}\n")
    with pytest.raises(ValueError, match="recognized chip"):
        run(show=True)


def test_combined_scan_filters_lineage_history_and_read_only_db(local):
    path = database(legacy=True)
    original = path.read_bytes()
    url = scan.MODELS + "?apps=vllm&license=license:mit&library=gguf&pipeline_tag=text-generation"
    run(save_url=url)
    calls = []
    packed = {"id": "other/pack", "sha": "a", "tags": ["base_model:quantized:org/base"]}
    tuned = {"id": "other/tune", "sha": "b", "tags": ["base_model:finetune:org/base"]}

    def fetch(endpoint, query, max_pages):
        assert endpoint == "/models" and max_pages == 2
        assert query["num_parameters"] == "max:19B" and query["apps"] == "vllm"
        assert query["filter"] == "gguf,license:mit" and "library" not in query
        assert query["pipeline_tag"] == "text-generation"
        calls.append(query["sort"])
        return [packed, tuned] if query["sort"] == "trendingScore" else [packed, {"id": "org/base"}]

    first = run(fetch, also_created=True, limit=150)
    assert calls == ["trendingScore", "createdAt"]
    assert not first["inventory_status_available"] and first["repositories"] == 3
    assert first["incumbents"] == [{"role": "coding", "model_id": "local:tag", "variant": "primary"}]
    base, tune = first["groups"]
    assert base["model"] == "org/base" and base["db_matches"] == ["local:tag"]
    assert len(base["repos"]) == 2 and tune["db_matches"] == []
    assert base["repos"][0]["revision"] == "new"
    tuned["sha"] = "c"
    second = run(fetch, limit=150)
    assert second["last_hf_scan"] == first["scanned_at"]
    assert [g["repos"][0]["revision"] for g in second["groups"]] == ["unchanged", "changed"]
    assert path.read_bytes() == original


def test_failure_does_not_mark_seen_or_advance_scan(local):
    path = database()
    with sqlite3.connect(path) as db:
        db.execute("UPDATE models SET inventory_status='removed'")
    assert scan.fleet()[1] == []

    def fail_second(endpoint, query, max_pages):
        if query["sort"] == "createdAt":
            raise SystemExit("offline")
        return [{"id": "org/model", "sha": "abc"}]

    with pytest.raises(SystemExit, match="offline"):
        run(fail_second, also_created=True)
    assert not scan.stored_hardware(None)[1].exists()
    assert run(fail_second)["groups"][0]["repos"][0]["revision"] == "new"
