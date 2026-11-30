"""AI provider adapters behind one interface.

Every adapter implements `structured(system, prompt, schema, cwd, timeout, cancel) -> (data, meta)` and returns a JSON
object. Subscription CLIs reuse the user's own sign-in (we never read or store their credentials); API providers use a
key stored with Windows DPAPI. Tools are disabled or sandboxed wherever the CLI allows it — the model only returns data.

`strict = True` providers get the strict schema variant (no free-form objects; params as JSON strings), which OpenAI-style
strict structured outputs, Gemini and Ollama grammars accept.
"""
from __future__ import annotations

import base64
import json
import re
import shutil
import subprocess
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path


class ProviderError(RuntimeError):
    pass


class ProviderCanceled(RuntimeError):
    pass


AUTH_HINT = re.compile(r"auth|login|log in|sign in|oauth|credential|api key|unauthori[sz]ed|401|403", re.I)


def run_process(cmd: list[str], stdin: str | None, cwd: Path, timeout: float, cancel: threading.Event) -> tuple[int, str, str]:
    """Run a CLI with a hard timeout; killed on cancel."""
    try:
        proc = subprocess.Popen(cmd, cwd=cwd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                text=True, encoding="utf-8", errors="replace", creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except OSError as exc:
        raise ProviderError(f"Could not start {Path(cmd[0]).name}: {exc}") from exc
    out: dict[str, str] = {}

    def comm():
        o, e = proc.communicate(stdin)
        out["o"], out["e"] = o, e

    th = threading.Thread(target=comm, daemon=True)
    th.start()
    deadline = time.monotonic() + timeout
    while th.is_alive():
        if cancel.wait(0.25):
            proc.kill(); th.join(5)
            raise ProviderCanceled("Canceled while waiting for the AI provider.")
        if time.monotonic() > deadline:
            proc.kill(); th.join(5)
            raise ProviderError(f"AI provider did not answer within {int(timeout)} s.")
    return proc.returncode, out.get("o", ""), out.get("e", "")


def http_json(url: str, body: dict | None, headers: dict, timeout: float, cancel: threading.Event) -> dict:
    """HTTP JSON request in a worker thread so cancellation is honoured promptly."""
    result: dict = {}

    def go():
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json", **headers}, method="POST" if body is not None else "GET")
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                result["v"] = json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            try:
                payload = json.loads(e.read().decode("utf-8", "replace"))
                msg = (payload.get("error") or {}).get("message") if isinstance(payload.get("error"), dict) else payload.get("error")
            except Exception:  # noqa: BLE001
                msg = None
            result["e"] = ProviderError(f"HTTP {e.code}: {msg or e.reason}")
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            result["e"] = ProviderError(f"Could not reach {url.split('/')[2]}: {getattr(e, 'reason', e)}")
        except json.JSONDecodeError:
            result["e"] = ProviderError("Provider returned invalid JSON.")

    th = threading.Thread(target=go, daemon=True)
    th.start()
    while th.is_alive():
        if cancel.wait(0.25):
            raise ProviderCanceled("Canceled while waiting for the AI provider.")
    if "e" in result:
        raise result["e"]
    return result["v"]


def extract_json(text: str):
    """Best-effort JSON object extraction from model text (fenced or bare)."""
    m = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.S)
    raw = m.group(1) if m else text[text.find("{"): text.rfind("}") + 1]
    try:
        return json.loads(raw)
    except (json.JSONDecodeError, ValueError):
        return None


_CACHE: dict[str, tuple[float, object]] = {}
_CACHE_LOCK = threading.Lock()


def cached(key: str, ttl: float, fn):
    """Tiny TTL cache for slow detection probes (process spawns, network checks)."""
    now = time.monotonic()
    with _CACHE_LOCK:
        hit = _CACHE.get(key)
        if hit and now - hit[0] < ttl:
            return hit[1]
    value = fn()
    with _CACHE_LOCK:
        _CACHE[key] = (now, value)
    return value


def _version(exe: str) -> str | None:
    return cached(f"version:{exe}", 300, lambda: _version_uncached(exe))


def _version_uncached(exe: str) -> str | None:
    try:
        out = subprocess.run([exe, "--version"], capture_output=True, text=True, timeout=15,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        lines = (out.stdout or out.stderr).strip().splitlines()
        return lines[0][:80] if lines else None
    except (OSError, subprocess.TimeoutExpired):
        return None


def _stage_images(images: list[Path] | None, cwd: Path) -> list[str]:
    """Copy images into the provider's working folder (CLIs only see their workspace) and return the file names."""
    names = []
    for img in images or []:
        dst = cwd / f"render_{Path(img).name}"
        if Path(img).resolve() != dst.resolve():
            shutil.copyfile(img, dst)
        names.append(dst.name)
    return names


def _user_content(prompt: str, images: list[Path] | None):
    if not images:
        return prompt
    return [{"type": "text", "text": prompt}] + [
        {"type": "image_url", "image_url": {"url": "data:image/png;base64," + base64.b64encode(Path(i).read_bytes()).decode()}} for i in images]


@dataclass
class ProviderConfig:
    model: str | None = None
    base_url: str | None = None
    api_key: str | None = None  # injected at call time only, never serialized


@dataclass
class Provider:
    id: str = ""
    name: str = ""
    kind: str = "cli-subscription"  # cli-subscription | api | local
    capabilities: list[str] = field(default_factory=list)
    command: str | None = None
    strict: bool = False
    needs_key: bool = False
    needs_model: bool = False
    setup: str = ""
    model_hint: str = ""
    tested: str = "fake-provider"  # what real-world verification exists
    config: ProviderConfig = field(default_factory=ProviderConfig)

    # ------------------------------------------------------------------ status
    def exe(self) -> str | None:
        return shutil.which(self.command) if self.command else None

    def installed(self) -> bool:
        return self.exe() is not None if self.command else True

    def problems(self) -> list[str]:
        p = []
        if self.command and not self.installed():
            p.append(f"{self.name} is not installed. {self.setup}")
        if self.needs_key and not self.config.api_key:
            p.append(f"Add an API key for {self.name} in Settings → AI Providers.")
        if self.needs_model and not self.config.model:
            p.append(f"Choose a model for {self.name} in Settings → AI Providers.")
        return p

    def structured(self, system: str, prompt: str, schema: dict, cwd: Path, timeout: float, cancel: threading.Event,
                   images: list[Path] | None = None) -> tuple[dict, dict]:
        raise NotImplementedError

    def sees_images(self) -> bool:
        return "image-understanding" in self.capabilities

    def list_models(self, timeout: float = 20) -> list[dict]:
        return []

    def _auth_wrap(self, msg: str) -> str:
        if AUTH_HINT.search(msg) and self.kind == "cli-subscription":
            return f"{msg} — sign in again with the {self.name} itself (run `{self.command}` in a terminal). AssetForge never handles your credentials."
        return msg


# ============================================================================ Claude Code CLI
class ClaudeCodeProvider(Provider):
    def __init__(self, config: ProviderConfig | None = None):
        super().__init__(id="claude-code", name="Claude Code CLI", kind="cli-subscription", command="claude",
                         capabilities=["text", "code", "structured", "image-understanding", "long-context"],
                         setup="Install Claude Code and run `claude` once to sign in.", model_hint="sonnet, opus, haiku or a full model id",
                         tested="real CLI reached; sign-in expired on the dev machine", config=config or ProviderConfig())

    def list_models(self, timeout: float = 20) -> list[dict]:
        return [{"id": a, "label": a.capitalize() + " (alias)"} for a in ("sonnet", "opus", "haiku")]

    def structured(self, system, prompt, schema, cwd, timeout, cancel, images=None):
        exe = self.exe()
        if not exe:
            raise ProviderError("Claude Code CLI is not installed (command `claude` not found).")
        stdin = prompt
        fmt = ["--output-format", "json"]
        if images:
            content = [{"type": "text", "text": prompt}] + [
                {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": base64.b64encode(Path(i).read_bytes()).decode()}}
                for i in images]
            stdin = json.dumps({"type": "user", "message": {"role": "user", "content": content}}) + "\n"
            fmt = ["--input-format", "stream-json", "--output-format", "stream-json", "--verbose"]
        cmd = [exe, "-p", *fmt, "--tools", "", "--no-session-persistence",
               "--json-schema", json.dumps(schema, separators=(",", ":")), "--system-prompt", system]
        if self.config.model:
            cmd += ["--model", self.config.model]
        code, out, err = run_process(cmd, stdin, cwd, timeout, cancel)
        env = None
        if images:
            for line in out.splitlines():
                try:
                    ev = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if isinstance(ev, dict) and ev.get("type") == "result":
                    env = ev
        else:
            try:
                env = json.loads(out)
            except json.JSONDecodeError:
                env = None
        if not isinstance(env, dict):
            raise ProviderError(f"Claude Code returned no result (exit {code}): {(err or out)[-300:]}")
        meta = {k: env.get(k) for k in ("duration_ms", "num_turns", "total_cost_usd", "terminal_reason", "usage")}
        if isinstance(env.get("modelUsage"), dict) and env["modelUsage"]:
            meta["model"] = max(env["modelUsage"], key=lambda m: (env["modelUsage"][m] or {}).get("costUSD") or 0)
        if env.get("is_error"):
            raise ProviderError(self._auth_wrap(f"Claude Code: {env.get('result') or env.get('terminal_reason') or 'unknown error'}"))
        data = env.get("structured_output")
        if data is None:
            data = extract_json(str(env.get("result", "")))
        if not isinstance(data, dict):
            raise ProviderError("Claude Code did not return a JSON object.")
        return data, meta


# ============================================================================ OpenAI Codex CLI
class CodexCliProvider(Provider):
    def __init__(self, config: ProviderConfig | None = None):
        super().__init__(id="codex", name="OpenAI Codex CLI", kind="cli-subscription", command="codex", strict=True,
                         capabilities=["text", "code", "structured", "tools"],
                         setup="Install with `npm i -g @openai/codex`, then run `codex login` (ChatGPT sign-in).",
                         model_hint="a model available to your account, e.g. gpt-5-codex", config=config or ProviderConfig())

    def structured(self, system, prompt, schema, cwd, timeout, cancel, images=None):
        exe = self.exe()
        if not exe:
            raise ProviderError("Codex CLI is not installed (command `codex` not found).")
        schema_path = cwd / "codex_schema.json"
        out_path = cwd / "codex_last_message.json"
        schema_path.write_text(json.dumps(schema), encoding="utf-8")
        out_path.unlink(missing_ok=True)
        cmd = [exe, "exec", "--json", "--sandbox", "read-only", "--skip-git-repo-check", "--output-schema", str(schema_path), "-o", str(out_path)]
        if self.config.model:
            cmd += ["--model", self.config.model]
        for img in images or []:
            cmd += ["-i", str(img)]
        cmd.append("-")  # prompt from stdin
        t0 = time.time()
        code, out, err = run_process(cmd, f"{system}\n\n{prompt}", cwd, timeout, cancel)
        if code != 0 or not out_path.exists():
            raise ProviderError(self._auth_wrap(f"Codex CLI exited with code {code}: {(err or out).strip()[-400:]}"))
        data = extract_json(out_path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ProviderError("Codex CLI did not return a JSON object.")
        usage: dict = {}
        for line in out.splitlines():  # --json: JSONL events; turn.completed carries the token usage
            try:
                ev = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(ev, dict) and ev.get("type") == "turn.completed" and isinstance(ev.get("usage"), dict):
                for k, v in ev["usage"].items():
                    if isinstance(v, (int, float)):
                        usage[k] = usage.get(k, 0) + v
        return data, {"duration_ms": int((time.time() - t0) * 1000), "usage": usage or None, "model": self.config.model}


# ============================================================================ Google Antigravity CLI (successor of Gemini CLI)
class AntigravityCliProvider(Provider):
    def __init__(self, config: ProviderConfig | None = None):
        super().__init__(id="antigravity", name="Antigravity CLI (Gemini)", kind="cli-subscription", command="agy", strict=True,
                         capabilities=["text", "code", "structured", "image-understanding", "long-context"],
                         setup="Install Google Antigravity CLI (`agy`) and sign in once by running `agy`.",
                         model_hint="see `agy models`, e.g. gemini-3.8-flash-medium", tested="real CLI structured output verified",
                         config=config or ProviderConfig())

    def list_models(self, timeout: float = 20) -> list[dict]:
        exe = self.exe()
        if not exe:
            return []
        try:
            out = subprocess.run([exe, "models"], capture_output=True, text=True, timeout=timeout, encoding="utf-8", errors="replace",
                                 creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
        except (OSError, subprocess.TimeoutExpired):
            return []
        models = []
        for line in out.splitlines():
            parts = line.split("\t")
            if len(parts) >= 2 and re.fullmatch(r"[a-z0-9.\-]+", parts[0].strip()):
                models.append({"id": parts[0].strip(), "label": parts[1].strip()})
        return models

    def structured(self, system, prompt, schema, cwd, timeout, cancel, images=None):
        exe = self.exe()
        if not exe:
            raise ProviderError("Antigravity CLI is not installed (command `agy` not found).")
        # agy does not read stdin in print mode and Windows caps command lines at ~32k chars, so the request goes in a file.
        req = cwd / "ASSET_REQUEST.md"
        names = _stage_images(images, cwd)
        extra = ("\n\n# Images to inspect\nOpen and look carefully at each of these image files in the current directory before answering: "
                 + ", ".join(names)) if names else ""
        req.write_text(f"{system}\n\n{prompt}{extra}", encoding="utf-8")
        schema_path = cwd / "agy_schema.json"
        schema_path.write_text(json.dumps(schema), encoding="utf-8")
        cmd = [exe, "--output-format", "json", "--json-schema", str(schema_path), "--sandbox", "--disable-slash-commands",
               "--print-timeout", f"{int(timeout)}s"]
        if self.config.model:
            cmd += ["--model", self.config.model]
        cmd.append("-p=Read the file ASSET_REQUEST.md in the current directory and follow it exactly. Do not modify any files. "
                   "Return only the structured JSON result it asks for.")
        code, out, err = run_process(cmd, None, cwd, timeout + 30, cancel)
        env = extract_json(out) if out.strip() else None
        if not isinstance(env, dict):
            raise ProviderError(self._auth_wrap(f"Antigravity CLI exited with code {code}: {(err or out).strip()[-400:]}"))
        meta = {"duration_ms": int(float(env.get("duration_seconds") or 0) * 1000), "num_turns": env.get("num_turns"), "usage": env.get("usage")}
        if env.get("status") not in (None, "SUCCESS"):
            raise ProviderError(self._auth_wrap(f"Antigravity CLI: {env.get('status')} {str(env.get('response', ''))[:300]}"))
        data = env.get("structured_output")
        if data is None:
            data = extract_json(str(env.get("response", "")))
        if not isinstance(data, dict):
            raise ProviderError("Antigravity CLI did not return a JSON object.")
        return data, meta


# ============================================================================ Gemini CLI (legacy)
class GeminiCliProvider(Provider):
    def __init__(self, config: ProviderConfig | None = None):
        super().__init__(id="gemini", name="Gemini CLI (legacy)", kind="cli-subscription", command="gemini", strict=True,
                         capabilities=["text", "code", "image-understanding", "long-context"],
                         setup="Install with `npm i -g @google/gemini-cli` and sign in (replaced by Antigravity CLI for most accounts since June 2026).",
                         model_hint="flash, pro or a full Gemini model id", config=config or ProviderConfig())

    def structured(self, system, prompt, schema, cwd, timeout, cancel, images=None):
        exe = self.exe()
        if not exe:
            raise ProviderError("Gemini CLI is not installed (command `gemini` not found).")
        req = cwd / "ASSET_REQUEST.md"
        req.write_text(f"{system}\n\n{prompt}\n\n# Output\nReturn ONLY a JSON object valid against this JSON Schema, no prose:\n{json.dumps(schema)}", encoding="utf-8")
        cmd = [exe, "--output-format", "json"]
        if self.config.model:
            cmd += ["-m", self.config.model]
        names = _stage_images(images, cwd)
        refs = (" Images: " + " ".join("@" + n for n in names)) if names else ""
        cmd += ["-p", "Read ASSET_REQUEST.md in the current directory and follow it exactly. Do not modify files. Reply with only the JSON object." + refs]
        code, out, err = run_process(cmd, None, cwd, timeout, cancel)
        env = extract_json(out) if out.strip() else None
        if code != 0 or not isinstance(env, dict):
            raise ProviderError(self._auth_wrap(f"Gemini CLI exited with code {code}: {(err or out).strip()[-400:]}"))
        if env.get("error"):
            raise ProviderError(self._auth_wrap(f"Gemini CLI: {env['error']}"))
        data = extract_json(str(env.get("response", "")))
        if not isinstance(data, dict):
            raise ProviderError("Gemini CLI did not return a JSON object.")
        return data, {"usage": env.get("stats")}


# ============================================================================ OpenRouter (paid API)
class OpenRouterProvider(Provider):
    URL = "https://openrouter.ai/api/v1"

    def __init__(self, config: ProviderConfig | None = None):
        super().__init__(id="openrouter", name="OpenRouter", kind="api", strict=True, needs_key=True, needs_model=True,
                         capabilities=["text", "code", "structured", "image-understanding"],
                         setup="Create an API key at openrouter.ai (paid, per-token billing) and paste it in Settings.",
                         model_hint="a model that supports structured outputs, e.g. anthropic/… or openai/…", config=config or ProviderConfig())

    def list_models(self, timeout: float = 20) -> list[dict]:
        try:
            data = http_json(f"{self.URL}/models", None, {}, timeout, threading.Event())
        except (ProviderError, ProviderCanceled):
            return []
        out = []
        for m in data.get("data", []):
            sp = m.get("supported_parameters")
            if isinstance(sp, list) and not ({"structured_outputs", "response_format"} & set(sp)):
                continue  # skip models that declare no structured output support
            out.append({"id": m.get("id"), "label": m.get("name") or m.get("display_name") or m.get("id")})
        return [m for m in out if m["id"]]

    def structured(self, system, prompt, schema, cwd, timeout, cancel, images=None):
        if not self.config.api_key:
            raise ProviderError("OpenRouter API key is not set.")
        if not self.config.model:
            raise ProviderError("Choose an OpenRouter model in Settings.")
        body = {"model": self.config.model, "stream": False,
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": _user_content(prompt, images)}],
                "response_format": {"type": "json_schema", "json_schema": {"name": "model_plan", "strict": True, "schema": schema}},
                "provider": {"require_parameters": True}, "usage": {"include": True}}
        t0 = time.time()
        res = http_json(f"{self.URL}/chat/completions", body, {"Authorization": f"Bearer {self.config.api_key}", "X-Title": "AssetForge AI"}, timeout, cancel)
        if res.get("error"):
            err = res["error"]
            raise ProviderError(f"OpenRouter: {err.get('message') if isinstance(err, dict) else err}")
        try:
            content = res["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError):
            raise ProviderError("OpenRouter returned no message content.") from None
        data = content if isinstance(content, dict) else extract_json(str(content))
        if not isinstance(data, dict):
            raise ProviderError("OpenRouter model did not return a JSON object.")
        return data, {"duration_ms": int((time.time() - t0) * 1000), "usage": res.get("usage"), "model": res.get("model")}


# ============================================================================ Ollama (local)
class OllamaProvider(Provider):
    def __init__(self, config: ProviderConfig | None = None):
        super().__init__(id="ollama", name="Ollama (local)", kind="local", strict=True, needs_model=True,
                         capabilities=["text", "structured"],
                         setup="Install Ollama from ollama.com and pull a model (e.g. `ollama pull qwen3`). Larger models plan far better.",
                         model_hint="an installed model", config=config or ProviderConfig())

    @property
    def base(self) -> str:
        return (self.config.base_url or "http://127.0.0.1:11434").rstrip("/")

    def installed(self) -> bool:
        return cached(f"ollama:{self.base}", 15, self._reachable)

    def _reachable(self) -> bool:
        try:
            http_json(f"{self.base}/api/tags", None, {}, 1.5, threading.Event())
            return True
        except (ProviderError, ProviderCanceled):
            return False

    def problems(self) -> list[str]:
        p = []
        if not self.installed():
            p.append(f"Ollama is not running at {self.base}. {self.setup}")
        if not self.config.model:
            p.append("Choose an Ollama model in Settings → AI Providers.")
        return p

    def list_models(self, timeout: float = 20) -> list[dict]:
        try:
            data = http_json(f"{self.base}/api/tags", None, {}, timeout, threading.Event())
        except (ProviderError, ProviderCanceled):
            return []
        return [{"id": m.get("name"), "label": f"{m.get('name')} ({(m.get('details') or {}).get('parameter_size', '?')})"} for m in data.get("models", []) if m.get("name")]

    def structured(self, system, prompt, schema, cwd, timeout, cancel, images=None):
        if not self.config.model:
            raise ProviderError("Choose an Ollama model in Settings.")
        body = {"model": self.config.model, "stream": False, "format": schema, "options": {"temperature": 0.4},
                "messages": [{"role": "system", "content": system},
                             {"role": "user", "content": prompt, **({"images": [base64.b64encode(Path(i).read_bytes()).decode() for i in images]} if images else {})}]}
        res = http_json(f"{self.base}/api/chat", body, {}, timeout, cancel)
        data = extract_json(str((res.get("message") or {}).get("content", "")))
        if not isinstance(data, dict):
            raise ProviderError("Ollama model did not return a JSON object.")
        return data, {"duration_ms": int((res.get("total_duration") or 0) / 1e6), "usage": {"input_tokens": res.get("prompt_eval_count"), "output_tokens": res.get("eval_count")}}


PROVIDER_CLASSES: dict[str, type[Provider]] = {
    "claude-code": ClaudeCodeProvider,
    "codex": CodexCliProvider,
    "antigravity": AntigravityCliProvider,
    "gemini": GeminiCliProvider,
    "openrouter": OpenRouterProvider,
    "ollama": OllamaProvider,
}


def make_provider(provider_id: str, config: ProviderConfig | None = None) -> Provider:
    cls = PROVIDER_CLASSES.get(provider_id)
    if not cls:
        raise ProviderError(f"Unknown provider '{provider_id}'.")
    return cls(config)


def describe(p: Provider, has_key: bool = False) -> dict:
    installed = p.installed()
    exe = p.exe()
    problems = p.problems()
    return {
        "id": p.id, "name": p.name, "kind": p.kind, "capabilities": p.capabilities, "installed": installed,
        "version": _version(exe) if exe else None, "setup": p.setup, "needs_key": p.needs_key, "has_key": has_key,
        "needs_model": p.needs_model, "model": p.config.model, "model_hint": p.model_hint, "base_url": p.config.base_url,
        "ready": not problems, "problems": problems, "tested": p.tested,
    }


def detect_providers() -> list[dict]:
    """Backwards-compatible detection used by /system (no config, no secrets)."""
    return [describe(cls()) for cls in PROVIDER_CLASSES.values()]
