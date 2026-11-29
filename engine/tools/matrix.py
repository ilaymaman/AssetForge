"""Build every rule-based category x style in Blender and write a contact sheet listing.

Usage: python tools/matrix.py <out_dir> [category ...]
"""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from assetforge_engine import blender  # noqa: E402
from assetforge_engine.config import TOOLKIT_DIR  # noqa: E402
from assetforge_engine.planner import RuleBasedPlanner  # noqa: E402

PROMPTS = {"chest": "treasure chest with a ruby", "crate": "wooden crate", "barrel": "barrel", "sword": "sword with a sapphire", "potion": "red potion"}
STYLES = ["stylized", "lowpoly", "studded", "realistic", "simulator", "cartoon", "stylized_realism", "scifi", "handpainted", "voxel"]

out = Path(sys.argv[1])
cats = sys.argv[2:] or list(PROMPTS)
exe = blender.detect()[0].path
for cat in cats:
    for st in STYLES:
        d = out / f"{cat}-{st}"
        d.mkdir(parents=True, exist_ok=True)
        spec = RuleBasedPlanner().plan(PROMPTS[cat], st, "Roblox")
        (d / "spec.json").write_text(spec.model_dump_json(indent=1))
        r = subprocess.run([exe, "-b", "--factory-startup", "--python-exit-code", "3", "--python", str(TOOLKIT_DIR / "run_job.py"), "--", str(d / "spec.json"), str(d / "out")],
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
        rep = d / "out" / "report.json"
        if r.returncode != 0 or not rep.exists():
            print(f"{cat}-{st}: FAILED\n" + r.stdout[-1500:])
            continue
        j = json.loads(rep.read_text())
        bad = [f"{c['id']}({c['detail']})" for c in j["checks"] if c["status"] != "pass"]
        print(f"{cat:7} {st:10} {j['stats']['triangles']:>6} tris {j['summary']['passed']}/{j['summary']['total']} {j['total_s']}s {'; '.join(bad)}")
