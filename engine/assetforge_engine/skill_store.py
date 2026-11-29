"""Skill library management (spec §6.7, §11): built-in skills (engine/skills, read-only) are overlaid by user skills in
data_dir/skills (custom skills and edited copies of built-ins). Every save keeps a version in history/ for rollback."""
from __future__ import annotations

import io
import json
import re
import shutil
import time
import zipfile
from pathlib import Path

from .skills import SKILLS_DIR, Skill, load_skills

MANIFEST_KEYS = ["name", "description", "version", "use_cases", "categories", "styles", "stages", "targets", "tags", "toolkit_ops",
                 "common_mistakes", "validation_criteria", "always", "enabled", "examples"]


class SkillError(ValueError):
    pass


def _valid_id(sid: str) -> str:
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{1,39}", sid):
        raise SkillError("Skill id must be 2-40 chars of a-z, 0-9 and '-'")
    return sid


class SkillStore:
    def __init__(self, data_dir: Path):
        self.user_dir = data_dir / "skills"
        self.user_dir.mkdir(parents=True, exist_ok=True)

    def all(self) -> list[Skill]:
        """User skills override built-ins with the same id."""
        merged = {s.id: s for s in load_skills(SKILLS_DIR)}
        for s in load_skills(self.user_dir):
            merged[s.id] = s
        return sorted(merged.values(), key=lambda s: s.id)

    def get(self, sid: str) -> Skill:
        for s in self.all():
            if s.id == sid:
                return s
        raise SkillError(f"Skill '{sid}' not found")

    def describe(self, s: Skill) -> dict:
        builtin = (SKILLS_DIR / s.id / "skill.json").is_file()
        overridden = builtin and s.path.parent == self.user_dir
        return {**s.summary(), "builtin": builtin, "modified": overridden, "doc": s.doc, "manifest": s.manifest,
                "history": self.history(s.id)}

    def history(self, sid: str) -> list[dict]:
        h = self.user_dir / sid / "history"
        out = []
        for f in sorted(h.glob("*.json")) if h.exists() else []:
            try:
                d = json.loads(f.read_text(encoding="utf-8"))
                out.append({"stamp": f.stem, "version": d["manifest"].get("version"), "note": d.get("note", "")})
            except (json.JSONDecodeError, KeyError):
                continue
        return out

    def save(self, sid: str, manifest: dict, doc: str, note: str = "edit") -> Skill:
        _valid_id(sid)
        if not isinstance(doc, str) or len(doc) > 60_000:
            raise SkillError("Skill document must be text under 60k characters")
        clean = {k: manifest[k] for k in MANIFEST_KEYS if k in manifest}
        for k in ("use_cases", "categories", "styles", "stages", "targets", "tags", "toolkit_ops", "common_mistakes", "validation_criteria"):
            if k in clean and (not isinstance(clean[k], list) or not all(isinstance(x, str) and len(x) < 300 for x in clean[k])):
                raise SkillError(f"{k} must be a list of short strings")
        clean.setdefault("name", sid)
        clean.setdefault("stages", ["plan"])
        clean["id"] = sid
        d = self.user_dir / sid
        (d / "history").mkdir(parents=True, exist_ok=True)
        try:
            prev = self.get(sid)
            stamp = time.strftime("%Y%m%d-%H%M%S") + f"-{int(time.time() * 1000) % 1000:03d}"
            (d / "history" / f"{stamp}.json").write_text(json.dumps({"manifest": prev.manifest, "doc": prev.doc, "note": note}), encoding="utf-8")
            clean["version"] = _bump(prev.manifest.get("version", "1.0.0"))
        except SkillError:
            clean.setdefault("version", "1.0.0")
        (d / "skill.json").write_text(json.dumps(clean, indent=2), encoding="utf-8")
        (d / "SKILL.md").write_text(doc, encoding="utf-8")
        return self.get(sid)

    def set_enabled(self, sid: str, enabled: bool) -> Skill:
        s = self.get(sid)
        return self.save(sid, {**s.manifest, "enabled": bool(enabled)}, s.doc, note="enabled" if enabled else "disabled")

    def rollback(self, sid: str, stamp: str) -> Skill:
        f = self.user_dir / sid / "history" / f"{stamp}.json"
        if not re.fullmatch(r"[0-9-]+", stamp) or not f.is_file():
            raise SkillError("Version not found")
        d = json.loads(f.read_text(encoding="utf-8"))
        return self.save(sid, d["manifest"], d["doc"], note=f"rollback to {stamp}")

    def reset_builtin(self, sid: str) -> Skill:
        if not (SKILLS_DIR / sid / "skill.json").is_file():
            raise SkillError("Not a built-in skill")
        d = self.user_dir / sid
        if d.exists():
            for f in ("skill.json", "SKILL.md"):
                (d / f).unlink(missing_ok=True)  # history is kept
        return self.get(sid)

    def delete(self, sid: str) -> None:
        if (SKILLS_DIR / sid / "skill.json").is_file():
            raise SkillError("Built-in skills cannot be deleted (disable them instead)")
        d = self.user_dir / _valid_id(sid)
        if not d.exists():
            raise SkillError("Skill not found")
        shutil.rmtree(d)

    def export_zip(self, sid: str) -> bytes:
        s = self.get(sid)
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("skill.json", json.dumps(s.manifest, indent=2))
            z.writestr("SKILL.md", s.doc)
        return buf.getvalue()

    def import_zip(self, data: bytes) -> Skill:
        try:
            z = zipfile.ZipFile(io.BytesIO(data))
            manifest = json.loads(z.read("skill.json"))
            doc = z.read("SKILL.md").decode("utf-8")
        except (zipfile.BadZipFile, KeyError, json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise SkillError("Package must be a .zip with skill.json and SKILL.md") from exc
        return self.save(_valid_id(str(manifest.get("id", ""))), manifest, doc, note="imported")


def _bump(v: str) -> str:
    parts = (v or "1.0.0").split(".")
    try:
        parts[-1] = str(int(parts[-1]) + 1)
    except ValueError:
        return "1.0.1"
    return ".".join(parts)
