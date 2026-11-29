"""Style library (spec §9): built-in styles (engine/styles) + user custom styles (data_dir/styles).

A style is structured metadata + reference images. Custom styles extend a built-in base (whose geometry/texture
parameters drive the toolkit) with their own art direction, palette, budgets, references and strength.
"""
from __future__ import annotations

import copy
import io
import json
import re
import shutil
import time
import uuid
import zipfile
from pathlib import Path

from .config import ENGINE_ROOT

BUILTIN_DIR = ENGINE_ROOT / "styles"
EDITABLE = ["name", "description", "artistic_direction", "shape_language", "silhouette", "proportions", "geometry", "bevels",
            "surface_complexity", "materials", "textures", "palette", "lighting", "rendering", "positive", "negative",
            "common_mistakes", "categories", "strength", "triangle_budget", "texture_resolution", "approved_examples", "rejected_examples"]
MAX_REF_BYTES = 15 * 1024 * 1024
HEX = re.compile(r"^#[0-9a-fA-F]{6}$")


class StyleError(ValueError):
    pass


def _image_kind(data: bytes) -> str | None:
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if data[:3] == b"\xff\xd8\xff":
        return "jpg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    return None


class StyleLibrary:
    def __init__(self, data_dir: Path):
        self.custom_dir = data_dir / "styles"
        self.custom_dir.mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------------ read
    def _dir(self, sid: str) -> Path:
        if not re.fullmatch(r"[a-z_]{3,24}|custom_[a-z0-9]{8}", sid):
            raise StyleError("Invalid style id")
        d = (self.custom_dir if sid.startswith("custom_") else BUILTIN_DIR) / sid
        if not (d / "style.json").is_file():
            raise StyleError(f"Style '{sid}' not found")
        return d

    def get(self, sid: str) -> dict:
        d = self._dir(sid)
        style = json.loads((d / "style.json").read_text(encoding="utf-8"))
        style["builtin"] = not sid.startswith("custom_")
        return style

    def ref_path(self, sid: str, rel: str) -> Path:
        d = self._dir(sid).resolve()
        p = (d / rel).resolve()
        if d not in p.parents or not p.is_file():
            raise StyleError("Reference not found")
        return p

    def list(self) -> list[dict]:
        out = []
        for root in (BUILTIN_DIR, self.custom_dir):
            for d in sorted(root.iterdir()) if root.exists() else []:
                if (d / "style.json").is_file():
                    try:
                        out.append(self.get(d.name))
                    except (StyleError, json.JSONDecodeError):
                        continue
        return out

    def base_of(self, sid: str) -> str:
        """Built-in style whose toolkit parameters a (custom) style uses."""
        return self.get(sid).get("base", sid) if sid.startswith("custom_") else sid

    # ------------------------------------------------------------------ write (custom only)
    def _write(self, sid: str, style: dict) -> dict:
        style["updated_at"] = time.time()
        (self.custom_dir / sid / "style.json").write_text(json.dumps(style, indent=2), encoding="utf-8")
        return self.get(sid)

    def create(self, base: str, name: str, copy_references: bool = True) -> dict:
        src = self.get(base)
        root_base = src.get("base", base) if base.startswith("custom_") else base
        sid = "custom_" + uuid.uuid4().hex[:8]
        d = self.custom_dir / sid
        (d / "references").mkdir(parents=True)
        style = copy.deepcopy(src)
        style.update({"id": sid, "name": name[:60] or "Custom style", "base": root_base, "version": "1.0.0", "strength": src.get("strength", 1.0),
                      "created_at": time.time(), "approved_examples": [], "rejected_examples": []})
        style.pop("builtin", None)
        refs = []
        if copy_references:
            sdir = self._dir(base)
            for r in src.get("references", []):
                f = sdir / r["file"]
                if f.is_file():
                    shutil.copyfile(f, d / r["file"])
                    refs.append(r)
        style["references"] = refs
        return self._write(sid, style)

    def update(self, sid: str, fields: dict) -> dict:
        if not sid.startswith("custom_"):
            raise StyleError("Built-in styles are read-only; duplicate it to customise.")
        style = self.get(sid)
        for k, v in fields.items():
            if k not in EDITABLE:
                raise StyleError(f"Field '{k}' is not editable")
            if k == "palette" and (not isinstance(v, list) or not all(isinstance(c, str) and HEX.match(c) for c in v) or len(v) > 12):
                raise StyleError("Palette must be up to 12 #rrggbb colors")
            if k == "strength" and not (isinstance(v, (int, float)) and 0 <= v <= 1):
                raise StyleError("Strength must be between 0 and 1")
            if k in ("positive", "negative", "common_mistakes", "categories", "approved_examples", "rejected_examples") and not (
                    isinstance(v, list) and all(isinstance(x, str) and len(x) <= 200 for x in v)):
                raise StyleError(f"{k} must be a list of short strings")
            if isinstance(v, str) and len(v) > 2000:
                raise StyleError(f"{k} is too long")
            style[k] = v
        style["version"] = _bump(style.get("version", "1.0.0"))
        return self._write(sid, style)

    def delete(self, sid: str) -> None:
        if not sid.startswith("custom_"):
            raise StyleError("Built-in styles cannot be deleted")
        shutil.rmtree(self._dir(sid))

    def add_reference(self, sid: str, data: bytes, category: str = "general", tags: list[str] | None = None, source: str = "User upload") -> dict:
        if not sid.startswith("custom_"):
            raise StyleError("Add references to a custom style (duplicate the built-in style first).")
        if len(data) > MAX_REF_BYTES:
            raise StyleError("Reference image is larger than 15 MB")
        kind = _image_kind(data)
        if not kind:
            raise StyleError("Only PNG, JPEG or WebP images are accepted")
        style = self.get(sid)
        rel = f"references/{uuid.uuid4().hex[:12]}.{kind}"
        (self.custom_dir / sid / rel).write_bytes(data)
        style.setdefault("references", []).append({"file": rel, "category": re.sub(r"[^a-z0-9_-]", "", category.lower())[:30] or "general",
                                                   "tags": [t[:30] for t in (tags or [])][:10], "source": source[:200], "license": "User-provided"})
        return self._write(sid, style)

    def remove_reference(self, sid: str, rel: str) -> dict:
        if not sid.startswith("custom_"):
            raise StyleError("Built-in references are read-only")
        style = self.get(sid)
        p = self.ref_path(sid, rel)
        p.unlink()
        style["references"] = [r for r in style.get("references", []) if r["file"] != rel]
        return self._write(sid, style)

    # ------------------------------------------------------------------ packages
    def export_zip(self, sid: str) -> bytes:
        d = self._dir(sid)
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            z.write(d / "style.json", "style.json")
            for r in self.get(sid).get("references", []):
                f = d / r["file"]
                if f.is_file():
                    z.write(f, r["file"])
        return buf.getvalue()

    def import_zip(self, data: bytes) -> dict:
        try:
            z = zipfile.ZipFile(io.BytesIO(data))
        except zipfile.BadZipFile as exc:
            raise StyleError("Not a style package (.zip)") from exc
        names = z.namelist()
        if "style.json" not in names or len(names) > 300:
            raise StyleError("Package must contain style.json (and at most 300 files)")
        total = sum(i.file_size for i in z.infolist())
        if total > 300 * 1024 * 1024:
            raise StyleError("Package is too large")
        style = json.loads(z.read("style.json"))
        base = style.get("base") or style.get("id")
        if base not in [s["id"] for s in self.list() if s["builtin"]]:
            base = "stylized"
        new = self.create(base, f"{style.get('name', 'Imported style')}"[:60], copy_references=False)
        sid = new["id"]
        fields = {k: v for k, v in style.items() if k in EDITABLE and k not in ("name",)}
        try:
            self.update(sid, fields)
        except StyleError:
            pass  # keep the base definition for fields that fail validation
        for r in style.get("references", []):
            rel = r.get("file", "")
            if not re.fullmatch(r"references/[A-Za-z0-9_.-]{1,80}", rel) or rel not in names:
                continue  # path traversal / missing files are skipped
            blob = z.read(rel)
            if _image_kind(blob) and len(blob) <= MAX_REF_BYTES:
                self.add_reference(sid, blob, r.get("category", "general"), r.get("tags"), r.get("source", "Imported package"))
        return self.get(sid)

    # ------------------------------------------------------------------ retrieval for generation (spec §9.6)
    def select_references(self, sid: str, prompt: str, category: str | None = None, k: int = 3) -> list[Path]:
        style = self.get(sid)
        words = set(re.findall(r"[a-z]+", (prompt or "").lower())) | ({category} if category else set())
        scored = []
        for i, r in enumerate(style.get("references", [])):
            score = 3 if r.get("category") in words else 0
            score += len(words & set(r.get("tags", [])))
            scored.append((score, -i, r))
        scored.sort(reverse=True)
        d = self._dir(sid)
        return [d / r["file"] for _, _, r in scored[:k] if (d / r["file"]).is_file()]

    def art_direction(self, sid: str) -> str:
        s = self.get(sid)
        strength = float(s.get("strength", 1.0))
        lines = [f"# Art direction: {s.get('name')} (style strength {strength:.0%})", s.get("artistic_direction", "")]
        for key, label in (("shape_language", "Shape language"), ("silhouette", "Silhouette"), ("proportions", "Proportions"), ("bevels", "Bevels"),
                           ("materials", "Materials"), ("textures", "Textures")):
            if s.get(key):
                lines.append(f"- {label}: {s[key]}")
        if s.get("palette"):
            lines.append("- Palette (use these colors): " + ", ".join(s["palette"]))
        if s.get("positive"):
            lines.append("- Do: " + "; ".join(s["positive"]))
        if s.get("negative"):
            lines.append("- Avoid: " + "; ".join(s["negative"]))
        if s.get("common_mistakes"):
            lines.append("- Common mistakes: " + "; ".join(s["common_mistakes"]))
        if s.get("rejected_examples"):
            lines.append("- Previously rejected (do not repeat): " + "; ".join(s["rejected_examples"][-5:]))
        return "\n".join(x for x in lines if x) + "\n"

    def palette_override(self, sid: str) -> dict:
        pal = self.get(sid).get("palette") or []
        keys = ["primary", "secondary", "accent", "gem"]
        return {k: c for k, c in zip(keys, pal) if HEX.match(c)}


def _bump(v: str) -> str:
    parts = (v or "1.0.0").split(".")
    try:
        parts[-1] = str(int(parts[-1]) + 1)
    except ValueError:
        return "1.0.1"
    return ".".join(parts)
