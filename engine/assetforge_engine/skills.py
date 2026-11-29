"""Skill library: structured manifests + Markdown, retrieved by relevance (never the whole library)."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

from .config import ENGINE_ROOT

SKILLS_DIR = ENGINE_ROOT / "skills"


@dataclass
class Skill:
    id: str
    manifest: dict
    doc: str
    path: Path

    @property
    def name(self) -> str:
        return self.manifest.get("name", self.id)

    def summary(self) -> dict:
        m = self.manifest
        return {k: m.get(k) for k in ("id", "name", "version", "description", "categories", "styles", "stages", "tags", "toolkit_ops")} | {"enabled": m.get("enabled", True)}


def load_skills(root: Path = SKILLS_DIR) -> list[Skill]:
    skills = []
    for d in sorted(p for p in root.iterdir() if p.is_dir() and not p.name.startswith(("_", "."))):
        mf, md = d / "skill.json", d / "SKILL.md"
        if not mf.is_file() or not md.is_file():
            continue
        try:
            manifest = json.loads(mf.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue
        skills.append(Skill(manifest.get("id", d.name), manifest, md.read_text(encoding="utf-8"), d))
    return skills


def _words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z]+", text.lower()) if len(w) > 2}


def retrieve(prompt: str, style: str, stage: str = "plan", target: str = "Roblox", category: str | None = None, limit: int = 5,
             skills: list[Skill] | None = None) -> list[tuple[Skill, float, list[str]]]:
    """Score skills for this request and return the top `limit` (plus always-on skills), with reasons."""
    skills = skills if skills is not None else load_skills()
    words = _words(prompt)
    scored = []
    for s in skills:
        m = s.manifest
        if not m.get("enabled", True):
            continue
        if stage not in m.get("stages", ["plan"]):
            continue
        if m.get("targets") and target not in m["targets"]:
            continue
        reasons, score = [], 0.0
        styles = m.get("styles", ["*"])
        if style in styles:
            score += 3; reasons.append(f"style:{style}")
        elif "*" not in styles:
            continue  # skill is for a different style
        cats = m.get("categories", ["*"])
        if category and category in cats:
            score += 4; reasons.append(f"category:{category}")
        tag_hits = words & {t.lower() for t in m.get("tags", [])}
        use_hits = {u for u in m.get("use_cases", []) if _words(u) and _words(u) <= words}
        if tag_hits:
            score += 2 * len(tag_hits); reasons.append("tags:" + ",".join(sorted(tag_hits)))
        if use_hits:
            score += 2 * len(use_hits); reasons.append("use:" + ",".join(sorted(use_hits)))
        if m.get("targets") and target in m["targets"]:
            score += 1; reasons.append(f"target:{target}")
        if m.get("always"):
            score += 100; reasons.append("always")
        if score > 0:
            scored.append((s, score, reasons))
    scored.sort(key=lambda x: -x[1])
    always = [x for x in scored if x[0].manifest.get("always")]
    rest = [x for x in scored if not x[0].manifest.get("always")]
    return always + rest[:limit]
