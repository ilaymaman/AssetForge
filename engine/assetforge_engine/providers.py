"""AI provider adapters: detection only for now.

Each provider declares capabilities. Detection checks that the CLI exists and reports its version;
it never reads or extracts credentials. Authentication is left to each CLI's own login flow.
"""
from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass, field, asdict


@dataclass
class ProviderInfo:
    id: str
    name: str
    kind: str  # "cli-subscription" | "api" | "local"
    capabilities: list[str]
    command: str | None = None
    installed: bool = False
    version: str | None = None
    status: str = "not_installed"  # not_installed | installed | not_configured
    setup: str = ""
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


PROVIDERS: list[ProviderInfo] = [
    ProviderInfo("claude-code", "Claude Code CLI", "cli-subscription",
                 ["text", "code", "structured", "image-understanding", "tools", "long-context"], "claude",
                 setup="Install Claude Code and run `claude` once to sign in."),
    ProviderInfo("codex", "OpenAI Codex CLI", "cli-subscription",
                 ["text", "code", "structured", "tools"], "codex",
                 setup="Install the Codex CLI (npm i -g @openai/codex) and sign in."),
    ProviderInfo("gemini", "Gemini CLI", "cli-subscription",
                 ["text", "code", "structured", "image-understanding", "long-context"], "gemini",
                 setup="Install the Gemini CLI (npm i -g @google/gemini-cli) and sign in."),
    ProviderInfo("ollama", "Ollama", "local", ["text", "structured"], "ollama",
                 setup="Install Ollama from ollama.com and pull a model."),
    ProviderInfo("openrouter", "OpenRouter", "api", ["text", "code", "structured", "image-understanding"], None,
                 status="not_configured", setup="Add an OpenRouter API key in Settings (paid API usage)."),
]


def _version(cmd: str) -> str | None:
    try:
        out = subprocess.run([cmd, "--version"], capture_output=True, text=True, timeout=15,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        text = (out.stdout or out.stderr).strip().splitlines()
        return text[0][:80] if text else None
    except (OSError, subprocess.TimeoutExpired):
        return None


def detect_providers() -> list[dict]:
    result = []
    for p in PROVIDERS:
        info = ProviderInfo(**{**asdict(p)})
        if p.command:
            exe = shutil.which(p.command)
            if exe:
                info.installed = True
                info.status = "installed"
                info.version = _version(exe)
                info.notes.append("Sign-in state is checked by the CLI itself when first used.")
        result.append(info.to_dict())
    return result
