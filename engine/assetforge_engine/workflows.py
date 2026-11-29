"""Visual workflow engine (spec §6.4, §21).

A workflow is a DAG of typed nodes. Each node type maps to a real engine operation (AI planning, Blender build,
validation gates, visual review, repair loops, reskins, re-bakes, human approval, export...). Conditional nodes route
execution through their `true`/`false` outputs; repair loops live inside the repair node so graphs stay acyclic.
"""
from __future__ import annotations

import copy
import json
import shutil
import threading
import time
from pathlib import Path
from typing import Any

T_TEXT, T_IMAGES, T_SPEC, T_ASSET, T_ASSETS, T_REVIEW, T_FLOW = "text", "images", "spec", "asset", "assets", "review", "flow"
COMPATIBLE = {(T_ASSET, T_ASSETS), (T_ASSETS, T_ASSET)}

P = lambda type_, default=None, **kw: {"type": type_, "default": default, **kw}  # noqa: E731

NODE_TYPES: dict[str, dict[str, Any]] = {
    # ---- inputs
    "prompt": {"label": "Text prompt", "group": "Input", "inputs": {}, "outputs": {"text": T_TEXT},
               "params": {"text": P("text", ""), "style": P("style", "stylized"), "export_target": P("enum", "Roblox", choices=["Roblox", "Unity", "Unreal Engine", "Godot", "Blender"])},
               "doc": "Asset description. Empty text uses the prompt given when the workflow is run."},
    "reference_images": {"label": "Reference images", "group": "Input", "inputs": {}, "outputs": {"images": T_IMAGES},
                         "params": {"uploads": P("uploads", [])}, "doc": "User reference images (uploaded files)."},
    "asset_input": {"label": "Existing asset", "group": "Input", "inputs": {}, "outputs": {"asset": T_ASSET},
                    "params": {"asset_id": P("asset", "")}, "doc": "Start from an asset in the library (empty = asset chosen at run time)."},
    "project_knowledge": {"label": "Project knowledge", "group": "Knowledge", "inputs": {}, "outputs": {"text": T_TEXT},
                          "params": {}, "doc": "The project's art direction and relevant knowledge entries."},
    "style_references": {"label": "Style references", "group": "Knowledge", "inputs": {"text": T_TEXT}, "outputs": {"images": T_IMAGES, "text": T_TEXT},
                         "params": {"style": P("style", ""), "count": P("int", 3, min=1, max=6)},
                         "doc": "Relevant style reference images + art direction text (empty style = prompt's style)."},
    # ---- AI
    "ai_planning": {"label": "AI asset planning", "group": "AI", "inputs": {"text": T_TEXT, "images": T_IMAGES, "knowledge": T_TEXT}, "outputs": {"spec": T_SPEC},
                    "required": ["text"], "params": {"provider": P("provider", "claude-code")},
                    "doc": "3D Artist agent designs a validated model plan (uses references when the provider sees images)."},
    "image_analysis": {"label": "Image analysis", "group": "AI", "inputs": {"images": T_IMAGES}, "outputs": {"text": T_TEXT}, "required": ["images"],
                       "params": {"provider": P("provider", "")}, "doc": "Art Director agent describes the style of the input images."},
    "image_generation": {"label": "Image generation", "group": "AI", "inputs": {"text": T_TEXT}, "outputs": {"images": T_IMAGES}, "required": ["text"],
                         "params": {"provider": P("text", "")}, "doc": "Concept images (requires an image-generation provider; none is configured yet).",
                         "available": False},
    "ai_modify": {"label": "AI modification", "group": "AI", "inputs": {"asset": T_ASSET}, "outputs": {"asset": T_ASSET}, "required": ["asset"],
                  "params": {"instruction": P("text", "Reduce the polygon count while keeping the silhouette"), "provider": P("provider", "claude-code")},
                  "doc": "Natural-language change; creates a new version."},
    # ---- geometry / materials / textures
    "procedural_geometry": {"label": "Procedural geometry", "group": "Blender", "inputs": {"text": T_TEXT}, "outputs": {"spec": T_SPEC}, "required": ["text"],
                            "params": {}, "doc": "Rule-based template plan (chest, crate, barrel, sword, potion) — no AI."},
    "blender_modeling": {"label": "Blender modeling", "group": "Blender", "inputs": {"spec": T_SPEC}, "outputs": {"asset": T_ASSET}, "required": ["spec"],
                         "params": {"bake": P("bool", True), "resolution": P("enum", 1024, choices=[512, 1024, 2048]), "renders": P("bool", True)},
                         "doc": "Builds the plan in Blender (geometry, UVs, materials, optional bake, renders, export)."},
    "material_generation": {"label": "Material variants", "group": "Blender", "inputs": {"asset": T_ASSET}, "outputs": {"assets": T_ASSETS}, "required": ["asset"],
                            "params": {"variants": P("variants", ["Iron", "Gold", "Diamond"])}, "doc": "Geometry-locked reskins (hash-verified)."},
    "texture_baking": {"label": "Texture baking", "group": "Blender", "inputs": {"asset": T_ASSET}, "outputs": {"asset": T_ASSET}, "required": ["asset"],
                       "params": {"resolution": P("enum", 2048, choices=[512, 1024, 2048])}, "doc": "Re-bakes textures on the locked mesh as a new version."},
    "uv_mapping": {"label": "UV check", "group": "Validation", "inputs": {"asset": T_ASSET}, "outputs": {"asset": T_ASSET, "passed": T_FLOW}, "required": ["asset"],
                   "params": {}, "doc": "Gate on the UV checks of the Blender build (UVs are unwrapped and packed during the build)."},
    "rendering": {"label": "Rendering", "group": "Blender", "inputs": {"asset": T_ASSET}, "outputs": {"asset": T_ASSET}, "required": ["asset"],
                  "params": {}, "doc": "Ensures multi-angle renders exist (re-renders the locked mesh if the build skipped them)."},
    # ---- validation / review / control
    "technical_validation": {"label": "Technical validation", "group": "Validation", "inputs": {"asset": T_ASSET}, "outputs": {"asset": T_ASSET, "passed": T_FLOW},
                             "required": ["asset"], "params": {"strict": P("bool", False)}, "doc": "Deterministic checks; strict = warnings also fail."},
    "visual_evaluation": {"label": "Visual evaluation", "group": "Validation", "inputs": {"asset": T_ASSET}, "outputs": {"asset": T_ASSET, "review": T_REVIEW},
                          "required": ["asset"], "params": {"provider": P("provider", "")}, "doc": "Quality Inspector agent reviews the actual renders."},
    "conditional": {"label": "Condition", "group": "Control", "inputs": {"asset": T_ASSET}, "outputs": {"true": T_ASSET, "false": T_ASSET}, "required": ["asset"],
                    "params": {"metric": P("enum", "review_pass", choices=["review_pass", "technical_score", "ai_estimate", "triangles"]),
                               "op": P("enum", ">=", choices=[">=", "<=", "=="]), "value": P("number", 90)},
                    "doc": "Routes the asset to the true or false branch."},
    "automated_repair": {"label": "Automated repair", "group": "Control", "inputs": {"asset": T_ASSET}, "outputs": {"asset": T_ASSET}, "required": ["asset"],
                         "params": {"retries": P("int", 2, min=1, max=4), "provider": P("provider", "")},
                         "doc": "Review → repair loop until the review passes or the retry limit is reached; every attempt is a version."},
    "human_approval": {"label": "Human approval", "group": "Control", "inputs": {"asset": T_ASSET}, "outputs": {"asset": T_ASSET}, "required": ["asset"],
                       "params": {"message": P("text", "Approve this asset to continue")}, "doc": "Pauses the run until you approve or reject."},
    "asset_comparison": {"label": "Asset comparison", "group": "Control", "inputs": {"a": T_ASSET, "b": T_ASSET}, "outputs": {"asset": T_ASSET, "text": T_TEXT},
                         "required": ["a", "b"], "params": {"metric": P("enum", "technical_score", choices=["technical_score", "ai_estimate", "triangles_low"])},
                         "doc": "Compares two assets/versions and passes on the better one."},
    "batch_generation": {"label": "Batch generation", "group": "Control", "inputs": {}, "outputs": {"assets": T_ASSETS},
                         "params": {"prompts": P("lines", ["wooden crate", "small barrel", "red potion"]), "style": P("style", "stylized"), "provider": P("provider", "rule-based"),
                                    "bake": P("bool", True)}, "doc": "Plans and builds several assets with shared settings."},
    "export": {"label": "Export", "group": "Output", "inputs": {"asset": T_ASSETS}, "outputs": {}, "required": ["asset"],
               "params": {"formats": P("formats", ["glb", "fbx"]), "prefix": P("text", "")}, "doc": "Copies validated files to the run's export folder."},
}


class WorkflowError(ValueError):
    pass


def _in_type(nt: str, port: str) -> str | None:
    return NODE_TYPES[nt]["inputs"].get(port)


def _out_type(nt: str, port: str) -> str | None:
    return NODE_TYPES[nt]["outputs"].get(port)


def validate_graph(graph: dict) -> list[str]:
    """Structural validation: known types, typed edges, required inputs, no cycles, a source node."""
    errs: list[str] = []
    nodes = {n.get("id"): n for n in graph.get("nodes", []) if isinstance(n, dict)}
    if not nodes:
        return ["The workflow has no nodes"]
    if len(nodes) > 80:
        errs.append("At most 80 nodes")
    for nid, n in nodes.items():
        if n.get("type") not in NODE_TYPES:
            errs.append(f"Node {nid}: unknown type '{n.get('type')}'")
        elif NODE_TYPES[n["type"]].get("available") is False:
            errs.append(f"Node {nid} ({NODE_TYPES[n['type']]['label']}): not available — {NODE_TYPES[n['type']]['doc']}")
    edges = [e for e in graph.get("edges", []) if isinstance(e, dict)]
    incoming: dict[str, set[str]] = {nid: set() for nid in nodes}
    adj: dict[str, list[str]] = {nid: [] for nid in nodes}
    for e in edges:
        s, t = e.get("source"), e.get("target")
        if s not in nodes or t not in nodes:
            errs.append(f"Edge {e.get('id')}: unknown endpoint")
            continue
        st, tt = nodes[s]["type"], nodes[t]["type"]
        if st not in NODE_TYPES or tt not in NODE_TYPES:
            continue
        so = _out_type(st, e.get("sourceHandle") or next(iter(NODE_TYPES[st]["outputs"]), ""))
        ti = _in_type(tt, e.get("targetHandle") or next(iter(NODE_TYPES[tt]["inputs"]), ""))
        if so is None or ti is None:
            errs.append(f"Edge {s}→{t}: unknown port")
        elif so != ti and (so, ti) not in COMPATIBLE and not (so == T_FLOW and ti == T_ASSET):
            errs.append(f"Edge {s}→{t}: cannot connect {so} to {ti}")
        incoming[t].add(e.get("targetHandle") or next(iter(NODE_TYPES[tt]["inputs"]), ""))
        adj[s].append(t)
    for nid, n in nodes.items():
        if n.get("type") in NODE_TYPES:
            for req in NODE_TYPES[n["type"]].get("required", []):
                if req not in incoming[nid]:
                    errs.append(f"Node {nid} ({NODE_TYPES[n['type']]['label']}): input '{req}' is not connected")
    # cycle detection (Kahn)
    indeg = {nid: 0 for nid in nodes}
    for s, ts in adj.items():
        for t in ts:
            indeg[t] += 1
    queue = [n for n, d in indeg.items() if d == 0]
    seen = 0
    while queue:
        n = queue.pop()
        seen += 1
        for t in adj[n]:
            indeg[t] -= 1
            if indeg[t] == 0:
                queue.append(t)
    if seen != len(nodes):
        errs.append("The workflow contains a cycle (use the repair node for loops)")
    if not any(nodes[n]["type"] in ("prompt", "asset_input", "batch_generation") for n in nodes if nodes[n].get("type") in NODE_TYPES):
        errs.append("Add a source node: Text prompt, Existing asset or Batch generation")
    return errs


def topo_order(graph: dict) -> list[str]:
    nodes = [n["id"] for n in graph["nodes"]]
    deps = {n: set() for n in nodes}
    for e in graph["edges"]:
        deps[e["target"]].add(e["source"])
    out, done = [], set()
    while len(out) < len(nodes):
        ready = [n for n in nodes if n not in done and deps[n] <= done]
        if not ready:
            raise WorkflowError("cycle")
        for n in ready:
            out.append(n)
            done.add(n)
    return out


# ------------------------------------------------------------------------------------------------ templates
def _wf(name, doc, nodes, edges, requires="", limitations=""):
    return {"name": name, "description": doc, "requires": requires, "limitations": limitations,
            "graph": {"nodes": [{"id": nid, "type": t, "params": p, "position": {"x": 40 + 250 * (col % 4), "y": 40 + 130 * row + 330 * (col // 4)}}
                                for nid, t, p, (col, row) in nodes],
                      "edges": [{"id": f"e{i}", "source": s, "sourceHandle": sh, "target": t, "targetHandle": th} for i, (s, sh, t, th) in enumerate(edges)]}}


def templates() -> list[dict]:
    review_loop = lambda style="stylized", quality_bake=True, res=1024, extra_nodes=(), extra_edges=(), provider="claude-code": (  # noqa: E731
        [("prompt", "prompt", {"text": "", "style": style}, (0, 1)), ("plan", "ai_planning", {"provider": provider}, (1, 1)),
         ("build", "blender_modeling", {"bake": quality_bake, "resolution": res, "renders": True}, (2, 1)),
         ("tech", "technical_validation", {"strict": False}, (3, 1)), ("review", "visual_evaluation", {}, (4, 1)),
         ("cond", "conditional", {"metric": "review_pass", "op": ">=", "value": 1}, (5, 1)),
         ("repair", "automated_repair", {"retries": 2}, (6, 2)), ("export", "export", {"formats": ["glb", "fbx", "blend"]}, (7, 1)), *extra_nodes],
        [("prompt", "text", "plan", "text"), ("plan", "spec", "build", "spec"), ("build", "asset", "tech", "asset"), ("tech", "asset", "review", "asset"),
         ("review", "asset", "cond", "asset"), ("cond", "true", "export", "asset"), ("cond", "false", "repair", "asset"), ("repair", "asset", "export", "asset"), *extra_edges])
    t = []
    n, e = review_loop()
    t.append(_wf("Text-to-3D prop", "Prompt → AI plan → build → technical checks → AI review → repair if needed → export.", n, e,
                 "An AI provider (planning) and an image-capable provider (review)."))
    n, e = review_loop(extra_nodes=[("refs", "reference_images", {"uploads": []}, (0, 2))], extra_edges=[("refs", "images", "plan", "images")])
    t.append(_wf("Reference image to 3D", "Prompt + reference images → AI plan that follows the references → build → review/repair → export.", n, e,
                 "An image-capable AI provider.", "References guide the plan; the toolkit composes parts, it does not reconstruct meshes from photos."))
    n, e = review_loop("simulator")
    t.append(_wf("Roblox simulator asset", "Simulator style, thick bevels and focal glow, reviewed and repaired, Roblox export.", n, e, "AI providers."))
    t.append(_wf("Low-poly asset", "Faceted low-poly prop from a template, validated and exported (no AI needed).",
                 [("prompt", "prompt", {"text": "", "style": "lowpoly"}, (0, 1)), ("proc", "procedural_geometry", {}, (1, 1)),
                  ("build", "blender_modeling", {"bake": True, "resolution": 512, "renders": True}, (2, 1)), ("tech", "technical_validation", {"strict": True}, (3, 1)),
                  ("export", "export", {"formats": ["glb", "fbx"]}, (4, 1))],
                 [("prompt", "text", "proc", "text"), ("proc", "spec", "build", "spec"), ("build", "asset", "tech", "asset"), ("tech", "asset", "export", "asset")],
                 "Nothing (offline).", "Template categories only: chest, crate, barrel, sword, potion."))
    n, e = review_loop("stylized", extra_nodes=[("style", "style_references", {"style": "stylized", "count": 3}, (0, 2))],
                       extra_edges=[("prompt", "text", "style", "text"), ("style", "images", "plan", "images"), ("style", "text", "plan", "knowledge")])
    t.append(_wf("Stylized fantasy asset", "Stylized references and art direction steer the AI plan; reviewed and repaired.", n, e, "Image-capable AI provider."))
    n, e = review_loop("realistic", res=2048)
    t.append(_wf("Realistic PBR asset", "Realistic style with 2048px PBR bake, reviewed and repaired.", n, e, "AI providers."))
    t.append(_wf("Equipment progression", "One AI-designed item, human approval, then geometry-locked Iron/Gold/Diamond/Mythical tiers.",
                 [("prompt", "prompt", {"text": "", "style": "simulator"}, (0, 1)), ("plan", "ai_planning", {"provider": "claude-code"}, (1, 1)),
                  ("build", "blender_modeling", {"bake": True, "resolution": 1024, "renders": True}, (2, 1)), ("approve", "human_approval", {"message": "Approve the base item before tiers are made"}, (3, 1)),
                  ("tiers", "material_generation", {"variants": ["Iron", "Gold", "Diamond", "Mythical"]}, (4, 1)), ("export", "export", {"formats": ["glb", "fbx"]}, (5, 1))],
                 [("prompt", "text", "plan", "text"), ("plan", "spec", "build", "spec"), ("build", "asset", "approve", "asset"), ("approve", "asset", "tiers", "asset"),
                  ("tiers", "assets", "export", "asset")], "AI provider for the base item."))
    t.append(_wf("Treasure chest progression", "Template chest → Wooden/Iron/Gold/Legendary tiers with identical geometry (offline).",
                 [("prompt", "prompt", {"text": "treasure chest", "style": "simulator"}, (0, 1)), ("proc", "procedural_geometry", {}, (1, 1)),
                  ("build", "blender_modeling", {"bake": True, "resolution": 1024, "renders": True}, (2, 1)),
                  ("tiers", "material_generation", {"variants": ["Wooden", "Iron", "Gold", "Legendary"]}, (3, 1)), ("export", "export", {"formats": ["glb", "fbx"]}, (4, 1))],
                 [("prompt", "text", "proc", "text"), ("proc", "spec", "build", "spec"), ("build", "asset", "tiers", "asset"), ("tiers", "assets", "export", "asset")], "Nothing (offline)."))
    t.append(_wf("Geometry-locked reskins", "Material variants of an existing asset; hashes prove geometry, topology and UVs are unchanged.",
                 [("in", "asset_input", {"asset_id": ""}, (0, 1)), ("tiers", "material_generation", {"variants": ["Stone", "Iron", "Gold", "Obsidian"]}, (1, 1)),
                  ("export", "export", {"formats": ["glb"]}, (2, 1))], [("in", "asset", "tiers", "asset"), ("tiers", "assets", "export", "asset")], "Nothing (offline)."))
    t.append(_wf("Asset repair", "Review an existing asset and repair it until it passes (bounded).",
                 [("in", "asset_input", {"asset_id": ""}, (0, 1)), ("repair", "automated_repair", {"retries": 2}, (1, 1)), ("export", "export", {"formats": ["glb"]}, (2, 1))],
                 [("in", "asset", "repair", "asset"), ("repair", "asset", "export", "asset")], "Image-capable AI provider."))
    t.append(_wf("Asset optimization", "AI reduces the triangle count, then strict technical validation.",
                 [("in", "asset_input", {"asset_id": ""}, (0, 1)), ("opt", "ai_modify", {"instruction": "Reduce the triangle count by about half while keeping the silhouette and key details"}, (1, 1)),
                  ("tech", "technical_validation", {"strict": True}, (2, 1)), ("export", "export", {"formats": ["glb"]}, (3, 1))],
                 [("in", "asset", "opt", "asset"), ("opt", "asset", "tech", "asset"), ("tech", "asset", "export", "asset")], "AI provider."))
    t.append(_wf("Material generation", "One geometry-locked material variant of an existing asset.",
                 [("in", "asset_input", {"asset_id": ""}, (0, 1)), ("mat", "material_generation", {"variants": ["Gold"]}, (1, 1)), ("export", "export", {"formats": ["glb"]}, (2, 1))],
                 [("in", "asset", "mat", "asset"), ("mat", "assets", "export", "asset")], "Nothing (offline)."))
    t.append(_wf("Texture baking", "Re-bake an existing asset at 2048px and re-render it.",
                 [("in", "asset_input", {"asset_id": ""}, (0, 1)), ("bake", "texture_baking", {"resolution": 2048}, (1, 1)), ("render", "rendering", {}, (2, 1)),
                  ("export", "export", {"formats": ["glb", "fbx"]}, (3, 1))],
                 [("in", "asset", "bake", "asset"), ("bake", "asset", "render", "asset"), ("render", "asset", "export", "asset")], "Nothing (offline)."))
    t.append(_wf("Existing asset improvement", "Repair an asset, then compare it with the original and keep the better one.",
                 [("in", "asset_input", {"asset_id": ""}, (0, 1)), ("repair", "automated_repair", {"retries": 2}, (1, 1)),
                  ("cmp", "asset_comparison", {"metric": "ai_estimate"}, (2, 1)), ("export", "export", {"formats": ["glb"]}, (3, 1))],
                 [("in", "asset", "repair", "asset"), ("in", "asset", "cmp", "a"), ("repair", "asset", "cmp", "b"), ("cmp", "asset", "export", "asset")], "Image-capable AI provider."))
    t.append(_wf("Batch asset collection", "Several props with shared style and settings, exported together.",
                 [("batch", "batch_generation", {"prompts": ["wooden crate", "small barrel", "red potion", "treasure chest"], "style": "stylized", "provider": "rule-based", "bake": True}, (0, 1)),
                  ("export", "export", {"formats": ["glb"]}, (1, 1))], [("batch", "assets", "export", "asset")], "Nothing for templates; an AI provider for other props."))
    return t


# ------------------------------------------------------------------------------------------------ runner
class Approval:
    def __init__(self):
        self.event = threading.Event()
        self.decision: bool | None = None
        self.note = ""


class WorkflowRunner:
    """Executes a validated graph inside a job, reusing the JobManager's Blender/AI machinery."""

    def __init__(self, jm, job_id: str, row: dict, meta: dict, ctx: dict):
        self.jm, self.job_id, self.row, self.meta, self.ctx = jm, job_id, row, meta, ctx
        self.graph = meta["workflow"]["graph"]
        self.inputs = meta.get("inputs") or {}
        self.work = jm.data_dir / "jobs" / job_id
        self.cancel = jm._cancel[job_id]
        self.values: dict[str, dict[str, Any]] = {}
        self.skipped: set[str] = set()
        self.state = {f"node:{n['id']}": "pending" for n in self.graph["nodes"]}
        self.exports: list[str] = []

    # ------------------------------------------------------------------ helpers
    def log(self, level, msg):
        self.jm.log(self.job_id, level, msg)

    def set_node(self, nid: str, status: str):
        self.state[f"node:{nid}"] = status
        self.jm._update(self.job_id, stages=self.state, stage=f"node:{nid}")

    def check_cancel(self):
        if self.cancel.is_set():
            raise WorkflowError("Canceled")

    def planner(self, pid: str | None, role: str):
        pid = pid or (self.ctx["pick_review_provider"](None) if role in ("quality_inspector", "art_director") else "claude-code")
        if not pid:
            raise WorkflowError("No image-capable AI provider is ready")
        p = self.jm.planner_factory(pid, role)
        problems = p.provider.problems()
        if problems:
            raise WorkflowError(" ".join(problems))
        return p

    def asset_spec_report(self, ref: dict) -> tuple[dict, dict, dict]:
        a = self.jm.db.one("SELECT * FROM assets WHERE id=?", (ref["asset_id"],))
        if not a:
            raise WorkflowError(f"Asset {ref['asset_id']} not found")
        v = self.jm.db.one("SELECT * FROM asset_versions WHERE asset_id=? AND version=?", (a["id"], ref.get("version") or a["current_version"]))
        return a, json.loads(v["spec"]), {**json.loads(v["report"]), "_dir": v["dir"], "_review": json.loads(v["review"]) if v["review"] else None}

    def build_new(self, spec: dict, quality: dict, collection=None) -> dict:
        import uuid
        spec = {**spec, "quality": quality}
        asset_id = uuid.uuid4().hex[:12]
        stages = {s: "pending" for s in ("model", "texture", "qa", "render", "export")}
        report, out = self.jm._build(self.job_id, spec, stages, self.work, asset_id, 1)
        if report is None:
            raise WorkflowError("Blender build failed")
        self.jm._save_version(self.job_id, asset_id, 1, out, spec, report, "workflow", None, self.row, {"collection": collection or self.meta.get("collection")})
        self.jm._update(self.job_id, stages=self.state)
        return {"asset_id": asset_id, "version": 1}

    def new_version(self, ref: dict, spec: dict, quality: dict, kind: str, summary: str, lock: bool = False) -> dict:
        a, parent_spec, rep = self.asset_spec_report(ref)
        spec = {**spec, "quality": quality}
        if lock:
            spec["geometry_lock"] = {"geometry_hash": rep["stats"].get("geometry_hash"), "uv_hash": rep["stats"].get("uv_hash"),
                                     "source_blend": str(Path(rep["_dir"]) / "model.blend")}
        version = (self.jm.db.one("SELECT MAX(version) AS v FROM asset_versions WHERE asset_id=?", (a["id"],))["v"] or 0) + 1
        stages = {s: "pending" for s in ("model", "texture", "qa", "render", "export")}
        report, out = self.jm._build(self.job_id, spec, stages, self.work, a["id"], version)
        if report is None:
            raise WorkflowError("Blender build failed")
        self.jm._save_version(self.job_id, a["id"], version, out, spec, report, kind, summary, self.row, None)
        self.jm._update(self.job_id, stages=self.state)
        return {"asset_id": a["id"], "version": version}

    def review(self, ref: dict, pid: str | None, tag: str) -> dict:
        a, spec, rep = self.asset_spec_report(ref)
        rd = Path(rep["_dir"]) / "renders"
        images = [rd / f"{v}.png" for v in ("three_quarter", "front", "side", "top") if (rd / f"{v}.png").exists()] or [Path(rep["_dir"]) / "thumbnail.png"]
        r = self.planner(pid, "quality_inspector").review(spec, rep, images, self.work, self.cancel, self.log, tag=tag)
        self.jm.db.execute("UPDATE asset_versions SET review=? WHERE asset_id=? AND version=?", (json.dumps(r), a["id"], ref.get("version") or a["current_version"]))
        return r

    def quality(self, bake=True, resolution=1024, renders=True) -> dict:
        base = dict(self.ctx["quality_for"](self.meta.get("quality_mode", "Standard")))
        base.update({"bake": bool(bake), "resolution": int(resolution), "renders": bool(renders), "review": False})
        return base

    # ------------------------------------------------------------------ execution
    def run(self) -> None:
        nodes = {n["id"]: n for n in self.graph["nodes"]}
        edges = self.graph["edges"]
        for nid in topo_order(self.graph):
            self.check_cancel()
            node = nodes[nid]
            ins = [e for e in edges if e["target"] == nid]
            # a node runs only if every connected input produced a value (untaken conditional branches skip downstream)
            gathered: dict[str, Any] = {}
            blocked = False
            for e in ins:
                out = self.values.get(e["source"], {})
                key = e.get("sourceHandle") or next(iter(NODE_TYPES[nodes[e["source"]]["type"]]["outputs"]), "")
                if e["source"] in self.skipped or key not in out:
                    blocked = True
                    continue
                th = e.get("targetHandle") or next(iter(NODE_TYPES[node["type"]]["inputs"]), "")
                val = out[key]
                if th in gathered and isinstance(gathered[th], list):
                    gathered[th] = gathered[th] + (val if isinstance(val, list) else [val])
                else:
                    gathered[th] = val
            required = NODE_TYPES[node["type"]].get("required", [])
            if (blocked and not gathered) or any(r not in gathered for r in required if any(
                    (e.get("targetHandle") or next(iter(NODE_TYPES[node["type"]]["inputs"]), "")) == r for e in ins)):
                self.skipped.add(nid)
                self.set_node(nid, "skipped")
                continue
            self.set_node(nid, "running")
            self.log("info", f"▶ {NODE_TYPES[node['type']]['label']} ({nid})")
            try:
                self.values[nid] = getattr(self, "n_" + node["type"])(node.get("params") or {}, gathered, nid)
            except WorkflowError as exc:
                self.set_node(nid, "failed")
                raise WorkflowError(f"{NODE_TYPES[node['type']]['label']} ({nid}): {exc}") from exc
            except Exception as exc:  # provider errors etc.
                self.set_node(nid, "failed")
                raise WorkflowError(f"{NODE_TYPES[node['type']]['label']} ({nid}): {exc}") from exc
            self.set_node(nid, "done")

    # ------------------------------------------------------------------ node implementations
    def n_prompt(self, p, i, nid):
        text = (p.get("text") or self.inputs.get("prompt") or "").strip()
        if not text:
            raise WorkflowError("No prompt text (set it on the node or when running the workflow)")
        self.ctx_style = p.get("style") or self.inputs.get("style") or "stylized"
        self.ctx_target = p.get("export_target") or "Roblox"
        return {"text": text}

    def n_reference_images(self, p, i, nid):
        paths = [self.ctx["upload_path"](u) for u in (p.get("uploads") or []) + (self.inputs.get("uploads") or [])]
        return {"images": [str(x) for x in paths if x]}

    def n_asset_input(self, p, i, nid):
        aid = p.get("asset_id") or self.inputs.get("asset_id")
        if not aid or not self.jm.db.one("SELECT id FROM assets WHERE id=?", (aid,)):
            raise WorkflowError("Choose an existing asset")
        return {"asset": {"asset_id": aid, "version": None}}

    def n_project_knowledge(self, p, i, nid):
        return {"text": self.ctx["project_knowledge"](self.row["project"], self.inputs.get("prompt", ""))}

    def n_style_references(self, p, i, nid):
        style = p.get("style") or getattr(self, "ctx_style", "stylized")
        lib = self.ctx["styles"]
        return {"images": [str(x) for x in lib.select_references(style, i.get("text", ""), k=int(p.get("count") or 3))], "text": lib.art_direction(style)}

    def n_ai_planning(self, p, i, nid):
        style = getattr(self, "ctx_style", "stylized")
        base = self.ctx["styles"].base_of(style)
        knowledge = i.get("knowledge") or ""
        if isinstance(knowledge, list):
            knowledge = "\n".join(knowledge)
        spec = self.planner(p.get("provider"), "3d_artist").plan(i["text"], base, getattr(self, "ctx_target", "Roblox"), self.work, self.cancel, self.log,
                                                              art_direction=knowledge or self.ctx["styles"].art_direction(style),
                                                              references=[Path(x) for x in (i.get("images") or [])])
        return {"spec": spec.model_dump()}

    def n_image_analysis(self, p, i, nid):
        r = self.planner(p.get("provider"), "art_director").analyze_style([Path(x) for x in i["images"]], self.work, self.cancel)
        return {"text": f"Reference analysis: {r.get('summary')}\nShapes: {r.get('shape_language')}\nMaterials: {r.get('materials')}\nPalette: {', '.join(r.get('palette', []))}"}

    def n_image_generation(self, p, i, nid):
        raise WorkflowError("No image-generation provider is configured")

    def n_ai_modify(self, p, i, nid):
        a, spec, rep = self.asset_spec_report(i["asset"])
        new, summary, ctype = self.planner(p.get("provider"), "3d_artist").revise(spec, p.get("instruction") or "", self.work, self.cancel, self.log, mode="modify", tag=f"modify_{nid}")
        return {"asset": self.new_version(i["asset"], new.model_dump(), self.quality(), "modify", f"[{ctype}] {summary}")}

    def n_procedural_geometry(self, p, i, nid):
        style = getattr(self, "ctx_style", "stylized")
        spec = self.ctx["rule_planner"].plan(i["text"], self.ctx["styles"].base_of(style), getattr(self, "ctx_target", "Roblox"))
        return {"spec": spec.model_dump()}

    def n_blender_modeling(self, p, i, nid):
        return {"asset": self.build_new(i["spec"], self.quality(p.get("bake", True), p.get("resolution", 1024), p.get("renders", True)))}

    def n_material_generation(self, p, i, nid):
        from .variants import VARIANTS, reskin_plan
        a, spec, rep = self.asset_spec_report(i["asset"])
        out = []
        for v in p.get("variants") or []:
            self.check_cancel()
            if v not in VARIANTS:
                raise WorkflowError(f"Unknown variant {v}")
            s = copy.deepcopy(spec)
            s["plan"] = reskin_plan(spec["plan"], v)
            s["name"] = f"{a['name']} — {v}"[:80]
            s["geometry_lock"] = {"geometry_hash": rep["stats"].get("geometry_hash"), "uv_hash": rep["stats"].get("uv_hash"), "source_blend": str(Path(rep["_dir"]) / "model.blend")}
            ref = self.build_new(s, self.quality(), collection=f"{a['name']} tiers")
            self.jm.db.execute("UPDATE assets SET parent_id=?, variant=? WHERE id=?", (a["id"], v, ref["asset_id"]))
            out.append(ref)
        return {"assets": out}

    def n_texture_baking(self, p, i, nid):
        a, spec, rep = self.asset_spec_report(i["asset"])
        return {"asset": self.new_version(i["asset"], spec, self.quality(True, p.get("resolution", 2048), True), "rebake", f"Re-baked at {p.get('resolution', 2048)}px", lock=True)}

    def n_uv_mapping(self, p, i, nid):
        a, spec, rep = self.asset_spec_report(i["asset"])
        bad = [c for c in rep["checks"] if c["group"] == "uvs" and c["status"] == "fail"]
        if bad:
            raise WorkflowError("UV checks failed: " + "; ".join(c["detail"] for c in bad))
        return {"asset": i["asset"], "passed": i["asset"]}

    def n_rendering(self, p, i, nid):
        a, spec, rep = self.asset_spec_report(i["asset"])
        if rep.get("renders"):
            return {"asset": i["asset"]}
        return {"asset": self.new_version(i["asset"], spec, self.quality(bool(rep.get("textures")), (rep.get("textures") or {}).get("resolution", 1024), True),
                                          "rerender", "Added multi-angle renders", lock=True)}

    def n_technical_validation(self, p, i, nid):
        a, spec, rep = self.asset_spec_report(i["asset"])
        bad = [c for c in rep["checks"] if c["status"] == "fail" or (p.get("strict") and c["status"] == "warn")]
        self.log("info" if not bad else "warn", f"Technical validation: score {rep['summary']['technical_score']}" + (f"; failing: {', '.join(c['label'] for c in bad)}" if bad else ""))
        if bad:
            raise WorkflowError("Technical validation failed: " + "; ".join(f"{c['label']} ({c['detail']})" for c in bad[:5]))
        return {"asset": i["asset"], "passed": i["asset"]}

    def n_visual_evaluation(self, p, i, nid):
        r = self.review(i["asset"], p.get("provider"), f"review_{nid}")
        return {"asset": i["asset"], "review": r}

    def n_conditional(self, p, i, nid):
        a, spec, rep = self.asset_spec_report(i["asset"])
        metric = p.get("metric", "review_pass")
        r = rep.get("_review")
        val = {"review_pass": 1 if (r and r.get("verdict") == "pass") else 0, "technical_score": rep["summary"]["technical_score"],
               "ai_estimate": (r or {}).get("estimate_avg", 0), "triangles": rep["stats"]["triangles"]}[metric]
        target = float(p.get("value", 1))
        ok = {">=": val >= target, "<=": val <= target, "==": val == target}[p.get("op", ">=")]
        self.log("info", f"Condition {metric} {p.get('op', '>=')} {target}: value {val} → {'true' if ok else 'false'} branch")
        return {"true": i["asset"]} if ok else {"false": i["asset"]}

    def n_automated_repair(self, p, i, nid):
        ref = i["asset"]
        pid = p.get("provider") or None
        for attempt in range(int(p.get("retries", 2)) + 1):
            self.check_cancel()
            a, spec, rep = self.asset_spec_report(ref)
            r = rep.get("_review") or self.review(ref, pid, f"repair_review_{nid}_{attempt}")
            if r["verdict"] == "pass":
                self.log("info", f"Repair loop: v{ref.get('version') or a['current_version']} passes review")
                return {"asset": ref}
            if attempt == int(p.get("retries", 2)):
                self.log("warn", "Repair limit reached; remaining issues are listed in the review")
                return {"asset": ref}
            issues = "\n".join(f"- [{x['severity']}] {x['area']}: {x['observation']} → {x['fix']}" for x in r["issues"])
            repairer = self.planner(self.meta.get("provider") if self.meta.get("provider") not in (None, "rule-based") else (pid or "claude-code"), "3d_artist")
            new, summary, ctype = repairer.revise(spec, issues, self.work, self.cancel, self.log, mode="repair", tag=f"repair_{nid}_{attempt}")
            ref = self.new_version(ref, new.model_dump(), self.quality(), "repair", f"[{ctype}] repair: {summary}")
        return {"asset": ref}

    def n_human_approval(self, p, i, nid):
        appr = Approval()
        self.jm._approvals[self.job_id] = appr
        self.jm._update(self.job_id, status="waiting", stage=f"node:{nid}")
        self.log("info", f"Waiting for approval: {p.get('message') or 'Approve to continue'} (asset {i['asset']['asset_id']})")
        try:
            while not appr.event.wait(0.5):
                self.check_cancel()
        finally:
            self.jm._approvals.pop(self.job_id, None)
        self.jm._update(self.job_id, status="running")
        if not appr.decision:
            raise WorkflowError(f"Rejected by reviewer{': ' + appr.note if appr.note else ''}")
        self.log("info", f"Approved{': ' + appr.note if appr.note else ''}")
        self.jm.db.execute("UPDATE assets SET status='approved' WHERE id=?", (i["asset"]["asset_id"],))
        return {"asset": i["asset"]}

    def n_asset_comparison(self, p, i, nid):
        def score(ref):
            a, s, rep = self.asset_spec_report(ref)
            m = p.get("metric", "technical_score")
            if m == "triangles_low":
                return -rep["stats"]["triangles"]
            if m == "ai_estimate":
                return (rep.get("_review") or {}).get("estimate_avg", 0)
            return rep["summary"]["technical_score"]
        sa, sb = score(i["a"]), score(i["b"])
        best = i["b"] if sb >= sa else i["a"]
        text = f"Comparison ({p.get('metric', 'technical_score')}): A={sa} B={sb} → {'B' if best is i['b'] else 'A'}"
        self.log("info", text)
        return {"asset": best, "text": text}

    def n_batch_generation(self, p, i, nid):
        out = []
        style = p.get("style") or "stylized"
        for prompt in p.get("prompts") or []:
            self.check_cancel()
            if p.get("provider", "rule-based") == "rule-based":
                spec = self.ctx["rule_planner"].plan(prompt, self.ctx["styles"].base_of(style), "Roblox").model_dump()
            else:
                spec = self.planner(p["provider"], "3d_artist").plan(prompt, self.ctx["styles"].base_of(style), "Roblox", self.work, self.cancel, self.log).model_dump()
            out.append(self.build_new(spec, self.quality(p.get("bake", True))))
        return {"assets": out}

    def n_export(self, p, i, nid):
        refs = i["asset"] if isinstance(i["asset"], list) else [i["asset"]]
        dst = self.jm.data_dir / "exports" / self.job_id
        dst.mkdir(parents=True, exist_ok=True)
        files = []
        for ref in refs:
            a, spec, rep = self.asset_spec_report(ref)
            src = Path(rep["_dir"])
            safe = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in f"{p.get('prefix', '')}{a['name']}")[:60]
            ver = ref.get("version") or a["current_version"]
            for fmt in p.get("formats") or ["glb"]:
                f = src / f"model.{fmt}"
                if not f.is_file():
                    raise WorkflowError(f"{a['name']}: no .{fmt} file")
                if fmt == "glb" and f.read_bytes()[:4] != b"glTF":
                    raise WorkflowError(f"{a['name']}: invalid GLB")
                target = dst / f"{safe}_v{ver}.{fmt}"
                shutil.copyfile(f, target)
                files.append(str(target))
            tex = src / "textures"
            if tex.is_dir():
                for png in tex.glob("*.png"):
                    shutil.copyfile(png, dst / f"{safe}_v{ver}_{png.name}")
        self.exports += files
        self.log("info", f"Exported {len(files)} files to {dst}")
        return {}
