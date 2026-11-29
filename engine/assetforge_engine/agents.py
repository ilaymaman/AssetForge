"""Configurable AI agents (spec §6.5, §8). Agents are data: role, instructions, provider/model, tools, skills, knowledge access,
permissions and retry limits. Planner/reviewer/art-director calls read their system instructions and provider from here."""
from __future__ import annotations

import json
import re
import time
import uuid

from .db import Database

ROLES = ["art_director", "concept_artist", "3d_artist", "texture_artist", "technical_artist", "quality_inspector", "knowledge_manager", "workflow_supervisor", "custom"]
TOOLS = ["toolkit_ops", "skill_library", "style_references", "project_knowledge", "render_images", "technical_report", "image_generation"]
PERMISSIONS = ["plan_models", "revise_models", "review_assets", "analyze_styles", "write_knowledge", "approve_assets", "spend_paid_api"]

DEFAULTS = [
    {"id": "art_director", "name": "Art Director", "role": "art_director",
     "description": "Interprets creative intent, keeps artistic consistency, selects references, defines shapes, proportions, colors and materials.",
     "instructions": ("You are the Art Director agent of AssetForge. Study the attached reference images of game props and extract the shared visual "
                      "style so other agents can reproduce it. Be concrete (shapes, proportions, bevel sizes, materials, texture treatment). "
                      "Palette: 3-8 dominant colors as #rrggbb. Return ONLY the JSON object."),
     "tools": ["style_references", "project_knowledge"], "permissions": ["analyze_styles"], "skills": []},
    {"id": "concept_artist", "name": "Concept Artist", "role": "concept_artist",
     "description": "Generates concepts, reference sheets and design variations in the selected style (needs an image-generation provider).",
     "instructions": "You are the Concept Artist agent. Produce clear concept imagery and orthographic references in the selected style.",
     "tools": ["image_generation", "style_references"], "permissions": [], "skills": []},
    {"id": "3d_artist", "name": "3D Artist", "role": "3d_artist",
     "description": "Plans mesh construction and produces structured Blender modeling plans with the AssetForge toolkit.",
     "instructions": ("You are the 3D Artist agent of AssetForge, a game-asset production tool. You design props by writing a MODEL PLAN:\n"
                      "structured JSON that composes parameterized, pre-built Blender toolkit operations. You never write code and never use tools.\n"
                      "Return ONLY the JSON object matching the schema. Every part must use a listed op and only that op's params, within the listed ranges.\n"
                      "Quality bar: a polished, game-ready prop with layered detail (primary forms, secondary trims, tertiary hardware), parts that touch\n"
                      "(no floating pieces), believable proportions for the requested style, and clear material/value contrast."),
     "tools": ["toolkit_ops", "skill_library", "style_references", "project_knowledge"], "permissions": ["plan_models", "revise_models"], "skills": ["plan-fundamentals"]},
    {"id": "texture_artist", "name": "Texture Artist", "role": "texture_artist",
     "description": "Materials, UV planning, procedural texturing, PBR maps and geometry-preserving reskins.",
     "instructions": "You are the Texture Artist agent. Choose material presets and colors that read clearly in the selected style.",
     "tools": ["skill_library"], "permissions": [], "skills": ["wood-and-metal-materials"]},
    {"id": "technical_artist", "name": "Technical Artist", "role": "technical_artist",
     "description": "Mesh optimization, topology and UV validation, budgets, pivots, scale and export preparation (deterministic checks).",
     "instructions": "You are the Technical Artist agent. Enforce triangle budgets, clean topology and engine-ready exports.",
     "tools": ["technical_report"], "permissions": [], "skills": ["roblox-optimization"]},
    {"id": "quality_inspector", "name": "Quality Inspector", "role": "quality_inspector",
     "description": "Inspects actual renders against the request and style, and writes actionable repair instructions.",
     "instructions": ("You are the Quality Inspector agent of AssetForge. You inspect ACTUAL rendered images of a generated 3D game prop\n"
                      "and judge it against the request and the selected art style. Be specific and visual: name the part, what you see, and a concrete\n"
                      "fix expressible as changes to the model plan (sizes, positions, counts, colors, added/removed parts). Scores are 0-10 estimates.\n"
                      "Use verdict \"needs_repair\" only for problems a player would notice (wrong/missing key features, floating or intersecting parts,\n"
                      "broken proportions, unreadable silhouette, materials that contradict the request or style). Return ONLY the JSON object."),
     "tools": ["render_images", "technical_report", "style_references"], "permissions": ["review_assets"], "skills": []},
    {"id": "knowledge_manager", "name": "Knowledge Manager", "role": "knowledge_manager",
     "description": "Records approved techniques and feedback, proposes skill and guideline improvements, keeps projects separate.",
     "instructions": ("You are the Knowledge Manager agent. From explicit user feedback and repeated outcomes, propose concise, reusable guideline "
                      "or skill improvements. Never generalize project-specific taste into global rules without evidence. Return ONLY the JSON object."),
     "tools": ["project_knowledge", "skill_library"], "permissions": ["write_knowledge"], "skills": []},
    {"id": "workflow_supervisor", "name": "Workflow Supervisor", "role": "workflow_supervisor",
     "description": "Coordinates stages, enforces dependencies and approvals, handles failures and controls retry limits.",
     "instructions": "You are the Workflow Supervisor. Respect retry limits and approvals; stop loops that do not converge.",
     "tools": [], "permissions": ["approve_assets"], "skills": []},
]


class AgentError(ValueError):
    pass


class AgentStore:
    def __init__(self, db: Database):
        self.db = db
        db.execute("""CREATE TABLE IF NOT EXISTS agents (id TEXT PRIMARY KEY, data TEXT NOT NULL, builtin INTEGER NOT NULL DEFAULT 0, updated_at REAL NOT NULL)""")
        for a in DEFAULTS:
            if not db.one("SELECT id FROM agents WHERE id=?", (a["id"],)):
                db.execute("INSERT INTO agents(id, data, builtin, updated_at) VALUES (?, ?, 1, ?)", (a["id"], json.dumps(self._norm(a)), time.time()))

    @staticmethod
    def _norm(a: dict) -> dict:
        out = {"id": a["id"], "name": a.get("name", a["id"])[:60], "role": a.get("role", "custom"), "description": a.get("description", "")[:600],
               "instructions": a.get("instructions", "")[:8000], "provider": a.get("provider"), "model": a.get("model"),
               "tools": [t for t in a.get("tools", []) if t in TOOLS], "skills": [s for s in a.get("skills", []) if isinstance(s, str)][:20],
               "knowledge": {"project": bool(a.get("knowledge", {}).get("project", True)), "style": bool(a.get("knowledge", {}).get("style", True)),
                             "global": bool(a.get("knowledge", {}).get("global", True))},
               "permissions": [p for p in a.get("permissions", []) if p in PERMISSIONS], "retry_limit": int(a.get("retry_limit", 3)),
               "enabled": bool(a.get("enabled", True))}
        if out["role"] not in ROLES:
            raise AgentError(f"Unknown role '{out['role']}'")
        if not 1 <= out["retry_limit"] <= 5:
            raise AgentError("Retry limit must be 1-5")
        return out

    def list(self) -> list[dict]:
        return [{**json.loads(r["data"]), "builtin": bool(r["builtin"]), "updated_at": r["updated_at"]} for r in self.db.all("SELECT * FROM agents ORDER BY builtin DESC, id")]

    def get(self, aid: str) -> dict:
        r = self.db.one("SELECT * FROM agents WHERE id=?", (aid,))
        if not r:
            raise AgentError(f"Agent '{aid}' not found")
        return {**json.loads(r["data"]), "builtin": bool(r["builtin"])}

    def by_role(self, role: str) -> dict | None:
        for a in self.list():
            if a["role"] == role and a["enabled"]:
                return a
        return None

    def save(self, a: dict, create: bool = False) -> dict:
        if create:
            a = {**a, "id": "agent_" + uuid.uuid4().hex[:8]}
        elif not self.db.one("SELECT id FROM agents WHERE id=?", (a.get("id"),)):
            raise AgentError("Agent not found")
        data = self._norm(a)
        if create:
            self.db.execute("INSERT INTO agents(id, data, builtin, updated_at) VALUES (?, ?, 0, ?)", (data["id"], json.dumps(data), time.time()))
        else:
            self.db.execute("UPDATE agents SET data=?, updated_at=? WHERE id=?", (json.dumps(data), time.time(), data["id"]))
        return self.get(data["id"])

    def delete(self, aid: str) -> None:
        r = self.db.one("SELECT builtin FROM agents WHERE id=?", (aid,))
        if not r:
            raise AgentError("Agent not found")
        if r["builtin"]:
            raise AgentError("Default agents can be edited or disabled, not deleted")
        self.db.execute("DELETE FROM agents WHERE id=?", (aid,))

    def reset(self, aid: str) -> dict:
        d = next((a for a in DEFAULTS if a["id"] == aid), None)
        if not d:
            raise AgentError("Only default agents can be reset")
        self.db.execute("UPDATE agents SET data=?, updated_at=? WHERE id=?", (json.dumps(self._norm(d)), time.time(), aid))
        return self.get(aid)


def slug(s: str) -> str:
    return re.sub(r"[^a-z0-9-]", "-", s.lower()).strip("-")[:40] or "skill"
