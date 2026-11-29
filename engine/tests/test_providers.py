"""Provider adapter tests. Real CLIs/APIs are never called: process and HTTP layers are mocked and the exact
commands / request bodies are asserted against the documented interfaces."""
import json
import sys
import threading

import pytest
from fastapi.testclient import TestClient

from assetforge_engine import providers as P
from assetforge_engine import secrets_store
from assetforge_engine.ai import normalize_output, plan_schema
from assetforge_engine.api import create_app
from assetforge_engine.db import Database
from assetforge_engine.ops import validate_plan

SCHEMA = {"type": "object", "properties": {"ok": {"type": "boolean"}}, "required": ["ok"], "additionalProperties": False}


# ------------------------------------------------------------------ strict schema + normalization
def _walk(node):
    if isinstance(node, dict):
        yield node
        for v in node.values():
            yield from _walk(v)
    elif isinstance(node, list):
        for v in node:
            yield from _walk(v)


def test_strict_schema_is_openai_strict_compatible():
    for obj in _walk(plan_schema(strict=True)):
        if obj.get("type") == "object":
            assert obj.get("additionalProperties") is False, obj
            assert set(obj.get("required", [])) == set(obj.get("properties", {})), obj


def test_strict_output_normalizes_to_valid_plan():
    data = {"name": "x", "category": "lantern", "design_notes": "",
            "materials": [{"id": "iron", "preset": "iron", "color": "#555555", "roughness": None, "metallic": None, "emission_strength": None, "opacity": None}],
            "parts": [{"name": "base", "op": "cylinder", "material": "iron", "accent_material": None, "params_json": "{\"radius\": 0.2, \"depth\": 0.05}",
                       "location": [0, 0, 0.025], "rotation": [0, 0, 0], "scale": [1, 1, 1], "mirror": [],
                       "array_json": "{\"type\": \"radial\", \"count\": 4, \"axis\": \"z\", \"arc\": 360}"}]}
    plan, errs = normalize_output(data)
    assert not errs
    v = validate_plan(plan)
    assert v["parts"][0]["params"]["radius"] == 0.2 and v["parts"][0]["array"]["count"] == 4


def test_strict_output_reports_bad_json_params():
    _, errs = normalize_output({"materials": [], "parts": [{"op": "box", "params_json": "{size: oops}"}]})
    assert errs and "params_json" in errs[0]


# ------------------------------------------------------------------ adapters (mocked transport)
def test_codex_command_and_output(tmp_path, monkeypatch):
    seen = {}

    def fake_run(cmd, stdin, cwd, timeout, cancel):
        seen["cmd"], seen["stdin"] = cmd, stdin
        out = cmd[cmd.index("-o") + 1]
        open(out, "w").write(json.dumps({"ok": True}))
        return 0, "", ""

    monkeypatch.setattr(P, "run_process", fake_run)
    prov = P.CodexCliProvider(P.ProviderConfig(model="gpt-test"))
    monkeypatch.setattr(prov, "exe", lambda: "codex")
    data, _ = prov.structured("SYS", "PROMPT", SCHEMA, tmp_path, 10, threading.Event())
    c = seen["cmd"]
    assert data == {"ok": True}
    assert c[:2] == ["codex", "exec"] and c[-1] == "-"
    assert c[c.index("--sandbox") + 1] == "read-only" and "--skip-git-repo-check" in c
    assert json.loads((tmp_path / "codex_schema.json").read_text()) == SCHEMA
    assert c[c.index("--model") + 1] == "gpt-test" and seen["stdin"].startswith("SYS")


def test_codex_failure_mentions_sign_in(tmp_path, monkeypatch):
    monkeypatch.setattr(P, "run_process", lambda *a: (1, "", "Error: not logged in. Run codex login"))
    prov = P.CodexCliProvider()
    monkeypatch.setattr(prov, "exe", lambda: "codex")
    with pytest.raises(P.ProviderError, match="sign in again"):
        prov.structured("s", "p", SCHEMA, tmp_path, 10, threading.Event())


def test_antigravity_uses_request_file_and_structured_output(tmp_path, monkeypatch):
    seen = {}

    def fake_run(cmd, stdin, cwd, timeout, cancel):
        seen["cmd"], seen["stdin"] = cmd, stdin
        return 0, json.dumps({"status": "SUCCESS", "structured_output": {"ok": True}, "duration_seconds": 3.5, "num_turns": 1}), ""

    monkeypatch.setattr(P, "run_process", fake_run)
    prov = P.AntigravityCliProvider(P.ProviderConfig(model="gemini-3.8-flash-medium"))
    monkeypatch.setattr(prov, "exe", lambda: "agy")
    data, meta = prov.structured("SYS", "PROMPT " * 5000, SCHEMA, tmp_path, 60, threading.Event())
    c = seen["cmd"]
    assert data == {"ok": True} and meta["duration_ms"] == 3500
    assert (tmp_path / "ASSET_REQUEST.md").read_text().startswith("SYS")
    assert "--sandbox" in c and "--json-schema" in c and c[-1].startswith("-p=Read the file ASSET_REQUEST.md")
    assert sum(len(x) for x in c) < 2000  # long prompt never goes on the command line
    assert "--mode" not in c  # plan mode turns agy into a coding planner


def test_gemini_parses_response_field(tmp_path, monkeypatch):
    monkeypatch.setattr(P, "run_process", lambda *a: (0, json.dumps({"response": "```json\n{\"ok\": true}\n```", "stats": {}}), ""))
    prov = P.GeminiCliProvider()
    monkeypatch.setattr(prov, "exe", lambda: "gemini")
    data, _ = prov.structured("s", "p", SCHEMA, tmp_path, 10, threading.Event())
    assert data == {"ok": True}
    assert "JSON Schema" in (tmp_path / "ASSET_REQUEST.md").read_text()


def test_openrouter_request_body(tmp_path, monkeypatch):
    seen = {}

    def fake_http(url, body, headers, timeout, cancel):
        seen.update(url=url, body=body, headers=headers)
        return {"choices": [{"message": {"content": "{\"ok\": true}"}}], "model": "m/x"}

    monkeypatch.setattr(P, "http_json", fake_http)
    prov = P.OpenRouterProvider(P.ProviderConfig(model="m/x", api_key="sk-test"))
    data, meta = prov.structured("SYS", "PROMPT", SCHEMA, tmp_path, 10, threading.Event())
    assert data == {"ok": True} and seen["url"].endswith("/api/v1/chat/completions")
    rf = seen["body"]["response_format"]
    assert rf["type"] == "json_schema" and rf["json_schema"]["strict"] is True and rf["json_schema"]["schema"] == SCHEMA
    assert seen["headers"]["Authorization"] == "Bearer sk-test"
    assert seen["body"]["messages"][0] == {"role": "system", "content": "SYS"}


@pytest.mark.real_problems
def test_openrouter_requires_key_and_model():
    p = P.OpenRouterProvider()
    assert any("API key" in x for x in p.problems()) and any("model" in x for x in p.problems())


def test_ollama_request_body(tmp_path, monkeypatch):
    seen = {}

    def fake_http(url, body, headers, timeout, cancel):
        seen.update(url=url, body=body)
        return {"message": {"content": "{\"ok\": true}"}, "total_duration": 2_000_000_000, "eval_count": 5}

    monkeypatch.setattr(P, "http_json", fake_http)
    prov = P.OllamaProvider(P.ProviderConfig(model="qwen3", base_url="http://127.0.0.1:11434"))
    data, meta = prov.structured("SYS", "PROMPT", SCHEMA, tmp_path, 10, threading.Event())
    assert data == {"ok": True} and meta["duration_ms"] == 2000
    assert seen["url"] == "http://127.0.0.1:11434/api/chat" and seen["body"]["format"] == SCHEMA and seen["body"]["stream"] is False


def test_http_cancel_returns_promptly(monkeypatch):
    import time
    import urllib.request

    def slow(*a, **k):
        time.sleep(5)

    monkeypatch.setattr(urllib.request, "urlopen", slow)
    ev = threading.Event()
    threading.Timer(0.3, ev.set).start()
    t0 = time.time()
    with pytest.raises(P.ProviderCanceled):
        P.http_json("http://127.0.0.1:9/x", {"a": 1}, {}, 30, ev)
    assert time.time() - t0 < 2


# ------------------------------------------------------------------ secrets + API
@pytest.mark.skipif(sys.platform != "win32", reason="DPAPI is Windows-only")
def test_dpapi_roundtrip_is_encrypted(tmp_path):
    db = Database(tmp_path / "t.db")
    secrets_store.set_secret(db, "openrouter", "sk-or-secret-123")
    raw = db.get_setting("secret:openrouter")
    assert "sk-or" not in raw and secrets_store.get_secret(db, "openrouter") == "sk-or-secret-123"
    secrets_store.set_secret(db, "openrouter", "")
    assert not secrets_store.has_secret(db, "openrouter")


@pytest.fixture()
def client(tmp_path):
    with TestClient(create_app(tmp_path)) as c:
        yield c


def test_provider_listing_and_config(client):
    ids = {p["id"] for p in client.get("/providers").json()}
    assert ids == {"claude-code", "codex", "antigravity", "gemini", "openrouter", "ollama"}
    r = client.put("/providers/ollama", json={"model": "qwen3", "base_url": "http://127.0.0.1:11434"}).json()
    assert r["model"] == "qwen3" and r["base_url"] == "http://127.0.0.1:11434"
    assert client.put("/providers/ollama", json={"base_url": "file:///etc/passwd"}).status_code == 422
    assert client.put("/providers/claude-code", json={"api_key": "x"}).status_code == 422


@pytest.mark.skipif(sys.platform != "win32", reason="DPAPI is Windows-only")
def test_api_key_never_returned(client):
    r = client.put("/providers/openrouter", json={"api_key": "sk-or-v1-supersecret", "model": "m/x"})
    assert r.status_code == 200 and r.json()["has_key"] is True
    everything = json.dumps(client.get("/providers").json()) + json.dumps(client.get("/system").json())
    assert "supersecret" not in everything


@pytest.mark.real_problems
def test_job_rejected_when_provider_not_configured(client):
    r = client.post("/jobs", json={"prompt": "a lantern", "style": "stylized", "provider": "openrouter"})
    assert r.status_code == 422 and "API key" in r.json()["detail"]
    assert client.post("/jobs", json={"prompt": "x", "style": "stylized", "provider": "bogus"}).status_code == 422
