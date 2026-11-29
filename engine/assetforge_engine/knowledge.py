"""AssetForge Knowledge (spec §18): persistent project + global knowledge with relevance retrieval, feedback learning,
Knowledge-Manager proposals that need human review, versioned updates, and optional Obsidian vault sync.

Knowledge is retrievable text, not model retraining. Project knowledge never leaks into other projects; promoting a
project preference into a global skill always requires an explicit user action.
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import time
import uuid
from pathlib import Path

from .db import Database

TYPES = ["art_direction", "technical_spec", "technique", "approved_asset", "rejected_feedback", "material_guideline", "palette",
         "naming", "export_settings", "generation_preference", "troubleshooting", "workflow", "tutorial", "script", "reference", "report"]
STAGE_PRIORITY = {
    "plan": {"art_direction": 3, "technique": 3, "rejected_feedback": 3, "generation_preference": 2, "material_guideline": 2, "palette": 2, "approved_asset": 1, "naming": 1},
    "review": {"rejected_feedback": 3, "art_direction": 3, "technical_spec": 2, "approved_asset": 1},
    "repair": {"technique": 3, "troubleshooting": 3, "rejected_feedback": 2},
}
SCHEMA = """
CREATE TABLE IF NOT EXISTS knowledge (
    id TEXT PRIMARY KEY, scope TEXT NOT NULL, type TEXT NOT NULL, title TEXT NOT NULL, body TEXT NOT NULL,
    tags TEXT NOT NULL DEFAULT '[]', categories TEXT NOT NULL DEFAULT '[]', styles TEXT NOT NULL DEFAULT '[]',
    status TEXT NOT NULL DEFAULT 'active', source TEXT NOT NULL DEFAULT 'user', version INTEGER NOT NULL DEFAULT 1,
    meta TEXT NOT NULL DEFAULT '{}', created_at REAL NOT NULL, updated_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_knowledge_scope ON knowledge(scope, status);
CREATE TABLE IF NOT EXISTS knowledge_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT, entry_id TEXT NOT NULL, version INTEGER NOT NULL, data TEXT NOT NULL, note TEXT, ts REAL NOT NULL
);
"""


class KnowledgeError(ValueError):
    pass


def _words(t: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", (t or "").lower()) if len(w) > 2}


def _list(v) -> list[str]:
    if v is None:
        return []
    if not isinstance(v, list) or not all(isinstance(x, str) for x in v):
        raise KnowledgeError("tags/categories/styles must be lists of strings")
    return [x.strip()[:40] for x in v if x.strip()][:20]


class KnowledgeStore:
    def __init__(self, db: Database):
        self.db = db
        for stmt in [s for s in SCHEMA.split(";") if s.strip()]:
            db.execute(stmt)

    # ------------------------------------------------------------------ CRUD
    def _out(self, r: dict | None) -> dict | None:
        if not r:
            return None
        return {**r, "tags": json.loads(r["tags"]), "categories": json.loads(r["categories"]), "styles": json.loads(r["styles"]), "meta": json.loads(r["meta"])}

    def get(self, eid: str) -> dict:
        e = self._out(self.db.one("SELECT * FROM knowledge WHERE id=?", (eid,)))
        if not e:
            raise KnowledgeError("Entry not found")
        return e

    def list(self, scope: str | None = None, status: str | None = "active", type_: str | None = None, q: str | None = None) -> list[dict]:
        sql, p = "SELECT * FROM knowledge WHERE 1=1", []
        if scope:
            sql += " AND scope=?"; p.append(scope)
        if status:
            sql += " AND status=?"; p.append(status)
        if type_:
            sql += " AND type=?"; p.append(type_)
        if q:
            sql += " AND (title LIKE ? OR body LIKE ? OR tags LIKE ?)"; p += [f"%{q}%"] * 3
        return [self._out(r) for r in self.db.all(sql + " ORDER BY updated_at DESC LIMIT 500", tuple(p))]

    def add(self, scope: str, type_: str, title: str, body: str, tags=None, categories=None, styles=None, status="active", source="user", meta=None) -> dict:
        self._validate(scope, type_, title, body, status)
        eid = "k_" + uuid.uuid4().hex[:10]
        now = time.time()
        self.db.execute("INSERT INTO knowledge(id, scope, type, title, body, tags, categories, styles, status, source, version, meta, created_at, updated_at) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?, ?)",
                        (eid, scope, type_, title[:160], body, json.dumps(_list(tags)), json.dumps(_list(categories)), json.dumps(_list(styles)),
                         status, source[:40], json.dumps(meta or {}), now, now))
        return self.get(eid)

    def update(self, eid: str, fields: dict, note: str = "edit") -> dict:
        cur = self.get(eid)
        merged = {**cur, **{k: v for k, v in fields.items() if k in ("scope", "type", "title", "body", "tags", "categories", "styles", "status", "meta")}}
        self._validate(merged["scope"], merged["type"], merged["title"], merged["body"], merged["status"])
        self.db.execute("INSERT INTO knowledge_history(entry_id, version, data, note, ts) VALUES (?, ?, ?, ?, ?)",
                        (eid, cur["version"], json.dumps(cur), note[:200], time.time()))
        self.db.execute("UPDATE knowledge SET scope=?, type=?, title=?, body=?, tags=?, categories=?, styles=?, status=?, meta=?, version=version+1, updated_at=? WHERE id=?",
                        (merged["scope"], merged["type"], merged["title"][:160], merged["body"], json.dumps(_list(merged["tags"])), json.dumps(_list(merged["categories"])),
                         json.dumps(_list(merged["styles"])), merged["status"], json.dumps(merged.get("meta") or {}), time.time(), eid))
        return self.get(eid)

    def history(self, eid: str) -> list[dict]:
        return [{"version": r["version"], "note": r["note"], "ts": r["ts"], "title": json.loads(r["data"])["title"]}
                for r in self.db.all("SELECT * FROM knowledge_history WHERE entry_id=? ORDER BY version DESC", (eid,))]

    def rollback(self, eid: str, version: int) -> dict:
        r = self.db.one("SELECT data FROM knowledge_history WHERE entry_id=? AND version=?", (eid, version))
        if not r:
            raise KnowledgeError("Version not found")
        d = json.loads(r["data"])
        return self.update(eid, {k: d[k] for k in ("scope", "type", "title", "body", "tags", "categories", "styles", "status")}, note=f"rollback to v{version}")

    def delete(self, eid: str) -> None:
        self.get(eid)
        self.db.execute("DELETE FROM knowledge WHERE id=?", (eid,))
        self.db.execute("DELETE FROM knowledge_history WHERE entry_id=?", (eid,))

    @staticmethod
    def _validate(scope, type_, title, body, status):
        if not scope or len(scope) > 120:
            raise KnowledgeError("Scope must be 'global' or a project name")
        if type_ not in TYPES:
            raise KnowledgeError(f"Unknown type '{type_}'")
        if not title or len(title) > 160:
            raise KnowledgeError("Title is required (max 160 chars)")
        if not isinstance(body, str) or len(body) > 50_000:
            raise KnowledgeError("Body must be text under 50k characters")
        if status not in ("active", "proposed", "archived"):
            raise KnowledgeError("Status must be active, proposed or archived")

    # ------------------------------------------------------------------ retrieval (spec §18 intelligent retrieval)
    def retrieve(self, project: str, prompt: str = "", category: str | None = None, style: str | None = None, stage: str = "plan",
                 access: dict | None = None, limit: int = 6) -> list[tuple[dict, float, list[str]]]:
        access = access or {"project": True, "global": True}
        scopes = ([project] if access.get("project", True) else []) + (["global"] if access.get("global", True) else [])
        if not scopes:
            return []
        rows = self.db.all(f"SELECT * FROM knowledge WHERE status='active' AND scope IN ({','.join('?' * len(scopes))})", tuple(scopes))
        words = _words(prompt) | ({category} if category else set())
        prio = STAGE_PRIORITY.get(stage, STAGE_PRIORITY["plan"])
        out = []
        for r in rows:
            e = self._out(r)
            reasons, score = [], float(prio.get(e["type"], 0))
            if score:
                reasons.append(f"type:{e['type']}")
            if e["type"] == "art_direction" and e["scope"] == project:
                score += 2; reasons.append("project art direction")
            if category and category in e["categories"]:
                score += 4; reasons.append(f"category:{category}")
            elif e["categories"] and category and category not in e["categories"]:
                score -= 3  # about a different kind of asset
            if style and style in e["styles"]:
                score += 2; reasons.append(f"style:{style}")
            hits = words & (_words(e["title"]) | set(e["tags"]) | _words(" ".join(e["tags"])))
            if hits:
                score += 1.5 * len(hits); reasons.append("match:" + ",".join(sorted(hits)[:4]))
            if e["scope"] == project:
                score += 0.5
            if score > 1:
                out.append((e, score, reasons))
        out.sort(key=lambda x: -x[1])
        return out[:limit]

    @staticmethod
    def as_prompt(entries: list[tuple[dict, float, list[str]]]) -> str:
        if not entries:
            return ""
        lines = ["\n# Relevant knowledge (from this project and global guidelines)"]
        for e, _, _ in entries:
            body = re.sub(r"\s+", " ", e["body"]).strip()[:700]
            lines.append(f"- [{e['type'].replace('_', ' ')} · {'global' if e['scope'] == 'global' else 'project'}] {e['title']}: {body}")
        return "\n".join(lines) + "\n"

    # ------------------------------------------------------------------ feedback learning
    def record_feedback(self, asset: dict, status: str, feedback: str | None) -> list[dict]:
        """Store explicit approval/rejection as project knowledge. Returns created entries (feedback is active, it is the user's own words)."""
        created = []
        cat, style, project = asset.get("category"), asset.get("style"), asset.get("project")
        if status == "rejected" and feedback:
            created.append(self.add(project, "rejected_feedback", f"Rejected {cat}: {feedback[:80]}",
                                    f"The user rejected '{asset['name']}' ({style} {cat}). Feedback: {feedback}\nOriginal prompt: {asset.get('prompt', '')}",
                                    tags=_tags(feedback), categories=[cat] if cat else [], styles=[style] if style else [], source="user-feedback",
                                    meta={"asset_id": asset["id"]}))
        elif status == "approved":
            created.append(self.add(project, "approved_asset", f"Approved {cat}: {asset['name'][:80]}",
                                    f"The user approved '{asset['name']}' ({style} {cat}). Prompt: {asset.get('prompt', '')}. Reuse its proportions and material choices for similar requests.",
                                    tags=[cat] if cat else [], categories=[cat] if cat else [], styles=[style] if style else [], source="user-approval",
                                    meta={"asset_id": asset["id"]}))
        return created

    def propose_guideline(self, project: str, guideline: str, rationale: str, categories=None, styles=None, promote_to_global=False,
                          target_skill: str | None = None, source="knowledge-manager") -> dict:
        return self.add(project, "generation_preference", guideline[:150], f"{guideline}\n\nRationale: {rationale}", categories=categories, styles=styles,
                        status="proposed", source=source, meta={"promote_to_global": bool(promote_to_global), "target_skill": target_skill})

    # ------------------------------------------------------------------ Obsidian (optional, spec §18)
    def obsidian_sync(self, vault: Path, assets: list[dict] | None = None) -> dict:
        vault = Path(vault)
        if not vault.is_dir():
            raise KnowledgeError("Obsidian vault folder not found")
        root = (vault / "AssetForge").resolve()
        root.mkdir(exist_ok=True)
        written = imported = 0
        exported_ids = set()
        for e in self.list(status=None):
            if e["status"] == "archived":
                continue
            folder = root / ("Global" if e["scope"] == "global" else "Projects" / Path(_safe(e["scope"]))) / e["type"].replace("_", " ").title()
            path = (folder / f"{_safe(e['title'])}.md").resolve()
            if root not in path.parents:
                continue
            folder.mkdir(parents=True, exist_ok=True)
            fm = {"assetforge_id": e["id"], "scope": e["scope"], "type": e["type"], "status": e["status"], "version": e["version"], "tags": e["tags"]}
            path.write_text("---\n" + "\n".join(f"{k}: {json.dumps(v)}" for k, v in fm.items()) + "\n---\n\n" + e["body"] + "\n", encoding="utf-8")
            exported_ids.add(e["id"])
            written += 1
        for a in assets or []:
            folder = root / "Projects" / _safe(a["project"]) / "Assets"
            folder.mkdir(parents=True, exist_ok=True)
            rep = a.get("report") or {}
            review = a.get("review") or {}
            thumb = a.get("_thumbnail")
            md = [f"# {a['name']}", f"- Status: **{a.get('status', 'draft')}** · Style: {a['style']} · Category: {a['category']} · v{a['current_version']}",
                  f"- Triangles: {rep.get('stats', {}).get('triangles')} · Technical score: {rep.get('summary', {}).get('technical_score')}",
                  f"- Prompt: {a.get('prompt', '')}"]
            if review:
                md.append(f"- AI review (estimate): {review.get('verdict')} {review.get('estimate_avg')}/10 — {review.get('summary', '')}")
            if a.get("feedback"):
                md.append(f"- Feedback: {a['feedback']}")
            if thumb and Path(thumb).is_file():
                shutil.copyfile(thumb, folder / f"{_safe(a['name'])}_{a['id']}.png")
                md.append(f"\n![[{_safe(a['name'])}_{a['id']}.png]]")
            (folder / f"{_safe(a['name'])}_{a['id']}.md").write_text("\n".join(md) + "\n", encoding="utf-8")
            written += 1
        inbox = root / "Inbox"
        inbox.mkdir(exist_ok=True)
        for note in sorted(inbox.glob("*.md"))[:200]:
            text = note.read_text(encoding="utf-8", errors="replace")[:50_000]
            digest = hashlib.sha256(text.encode()).hexdigest()[:16]
            if self.db.one("SELECT id FROM knowledge WHERE meta LIKE ?", (f'%"obsidian_digest": "{digest}"%',)):
                continue
            fm, body = _frontmatter(text)
            scope = str(fm.get("scope") or "global")[:120]
            type_ = fm.get("type") if fm.get("type") in TYPES else "technique"
            self.add(scope, type_, str(fm.get("title") or note.stem)[:160], body.strip() or note.stem, tags=[t for t in fm.get("tags", []) if isinstance(t, str)] if isinstance(fm.get("tags"), list) else [],
                     source="obsidian", meta={"obsidian_digest": digest, "note": note.name})
            imported += 1
        return {"vault": str(vault), "folder": str(root), "written": written, "imported": imported}


def _safe(s: str) -> str:
    return re.sub(r"[^A-Za-z0-9 _.-]", "_", s or "untitled").strip()[:80] or "untitled"


def _tags(text: str) -> list[str]:
    keys = ["proportions", "realistic", "detail", "polygon", "materials", "silhouette", "style", "color", "scale", "bevel", "texture"]
    return [k for k in keys if k in (text or "").lower()]


def _frontmatter(text: str) -> tuple[dict, str]:
    if not text.startswith("---"):
        return {}, text
    end = text.find("\n---", 3)
    if end < 0:
        return {}, text
    fm = {}
    for line in text[3:end].splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            v = v.strip()
            try:
                fm[k.strip()] = json.loads(v)
            except json.JSONDecodeError:
                fm[k.strip()] = v.strip('"')
    return fm, text[end + 4:]
