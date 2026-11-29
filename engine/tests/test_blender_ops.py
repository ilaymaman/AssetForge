import json
import subprocess

import pytest

from assetforge_engine import blender
from assetforge_engine.config import TOOLKIT_DIR

INSTALLS = blender.detect()


@pytest.mark.skipif(not INSTALLS, reason="Blender not installed")
def test_every_op_builds_healthy_geometry(tmp_path):
    out = tmp_path / "smoke.json"
    script = TOOLKIT_DIR.parent / "tests" / "blender_ops_smoke.py"
    subprocess.run([INSTALLS[0].path, "-b", "--factory-startup", "--python-exit-code", "3", "--python", str(script), "--", str(TOOLKIT_DIR), str(out)],
                   capture_output=True, timeout=600, check=True)
    results = json.loads(out.read_text())
    bad = [r for r in results if not r["ok"]]
    assert not bad, bad[:3]
    assert len({r["op"] for r in results}) >= 28


@pytest.mark.skipif(not INSTALLS, reason="Blender not installed")
def test_qa_detects_deliberate_defects(tmp_path):
    out = tmp_path / "qa.json"
    script = TOOLKIT_DIR.parent / "tests" / "blender_qa_defects.py"
    subprocess.run([INSTALLS[0].path, "-b", "--factory-startup", "--python-exit-code", "3", "--python", str(script), "--", str(TOOLKIT_DIR), str(out)],
                   capture_output=True, timeout=300, check=True)
    r = json.loads(out.read_text())
    assert r["clean_normals"] == "pass"
    assert r["flipped_face"]["status"] == "fail" and r["flipped_face"]["value"] >= 1
    assert r["degenerate_face"]["status"] == "fail"
    assert r["hole"]["status"] == "warn" and r["hole"]["value"] == 4
    assert r["no_material"]["status"] == "fail"
    assert r["no_uvs"]["status"] == "fail"
    assert r["unapplied_scale"]["status"] == "fail"
    assert r["unwelded_seam"]["status"] == "warn" and r["unwelded_seam"]["value"] >= 1
    assert r["touching_parts"]["status"] == "pass"  # separate parts that touch are not duplicates
